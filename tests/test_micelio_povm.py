"""
Pruebas matemáticas y biológicas para la simulación de Micelio unicelular POVM:
  - Completitud exacta del conjunto POVM: sum_m (M_m^dagger M_m) = I.
  - Ecuación exacta de actualización: rho' = (M_m rho M_m^dagger) / Tr(M_m^dagger M_m rho).
  - Invariantes de matriz de densidad (hermiticidad, semidefinición positiva, Tr=1).
  - Comportamiento de "lámpara" (enfoque en nutrientes, exclusión de toxinas fuera de la traza).
  - Invariante unicelular estricto (1 sola componente 8-conexa tras crecimiento y poda).
  - Búsqueda y absorción real de nutrientes en los tres escenarios.
"""
from __future__ import annotations

import unittest

import numpy as np

from micelio_gui import _rgb_to_ppm_bytes, render_rho_heatmap_rgb
from micelio_povm import MyceliumSimulation, POVMQuantumBrain, POVM_CHANNELS


class TestPOVMQuantumBrain(unittest.TestCase):
    def test_povm_completeness_and_luders_formula(self) -> None:
        brain = POVMQuantumBrain(width=120, height=90, grid_x=6, grid_y=4, seed=7)
        dim = brain.dim

        nut = np.zeros(dim, dtype=np.float64)
        nut[3] = 1.4
        nut[14] = 0.9
        tox = np.zeros(dim, dtype=np.float64)
        tox[9] = 1.0
        front = np.linspace(0.2, 1.0, dim)
        vein = np.ones(dim) * 0.4

        ops = brain.build_povm(
            nut_sense=nut,
            tox_sense=tox,
            frontier_sense=front,
            vein_sense=vein,
            energy_ratio=0.9,
        )

        # 1) Completitud exacta: sum_m (M_m^dagger @ M_m) = I
        total_e = np.zeros((dim, dim), dtype=np.complex128)
        prob_sum = 0.0
        for name in POVM_CHANNELS:
            m_op = ops[name]
            e_m = m_op.conj().T @ m_op
            # Cada efecto E_m debe ser hermítico semidefinido positivo
            self.assertLess(np.linalg.norm(e_m - e_m.conj().T), 1e-11)
            eig_e = np.linalg.eigvalsh(e_m).real
            self.assertGreaterEqual(float(eig_e.min()), -1e-11)
            total_e += e_m
            prob_sum += float(np.real(np.trace(e_m @ brain.rho)))

        identity = np.eye(dim, dtype=np.complex128)
        self.assertLess(float(np.linalg.norm(total_e - identity, ord="fro")), 1e-10)
        self.assertAlmostEqual(prob_sum, 1.0, places=10)

        # 2) Verificación directa de la ecuación exacta rho' = (M rho M†) / Tr(M† M rho)
        m_nut = ops["nutrientes"]
        expected_denom = float(np.real(np.trace(m_nut.conj().T @ m_nut @ brain.rho)))
        expected_rho = (m_nut @ brain.rho @ m_nut.conj().T) / expected_denom

        rho_prime, denom = brain.apply_povm_update(brain.rho, m_nut)
        self.assertAlmostEqual(denom, expected_denom, places=12)
        self.assertLess(float(np.linalg.norm(rho_prime - expected_rho, ord="fro")), 1e-10)

        # 3) Invariantes de matriz de densidad
        self.assertLess(float(np.linalg.norm(rho_prime - rho_prime.conj().T)), 1e-12)
        self.assertAlmostEqual(float(np.real(np.trace(rho_prime))), 1.0, places=12)
        self.assertGreaterEqual(float(np.linalg.eigvalsh(rho_prime).real.min()), -1e-12)

    def test_lamp_focuses_on_nutrients_and_excludes_toxins(self) -> None:
        brain = POVMQuantumBrain(width=120, height=90, grid_x=6, grid_y=4, seed=11)
        dim = brain.dim
        rho_uniform = np.eye(dim, dtype=np.complex128) / dim

        nut = np.zeros(dim)
        nut[5] = 2.0
        tox = np.zeros(dim)
        tox[18] = 1.5
        front = np.ones(dim) * 0.3
        vein = np.ones(dim) * 0.3

        ops = brain.build_povm(nut, tox, front, vein, energy_ratio=1.0)

        # La lámpara M_nutrientes debe concentrar traza en el sector 5
        rho_nut, _ = brain.apply_povm_update(rho_uniform, ops["nutrientes"])
        diag_nut = np.real(np.diag(rho_nut))
        self.assertGreater(float(diag_nut[5]), float(np.mean(diag_nut)) * 2.0)

        # La lámpara M_evitar debe expulsar el sector tóxico 18 fuera de la traza
        rho_avoid, _ = brain.apply_povm_update(rho_uniform, ops["evitar"])
        diag_avoid = np.real(np.diag(rho_avoid))
        self.assertLess(float(diag_avoid[18]), float(np.mean(diag_avoid)) * 0.25)


class TestMyceliumSimulation(unittest.TestCase):
    def test_unicellular_connectivity_and_foraging_all_scenarios(self) -> None:
        for scenario in ("forrajeo", "red_vascular", "laberinto"):
            with self.subTest(scenario=scenario):
                sim = MyceliumSimulation(
                    width=160, height=120, scenario=scenario, seed=42
                )
                self.assertEqual(sim.count_connected_components(), 1)

                for step in range(1, 261):
                    sim.step()
                    if step in (40, 120, 200, 260):
                        self.assertEqual(
                            sim.count_connected_components(),
                            1,
                            f"El micelio se fragmentó en {scenario} paso {step}",
                        )

                # Debe crecer, absorber nutrientes reales y haber ejercido poda adaptativa
                self.assertGreater(int(sim.alive.sum()), 120)
                self.assertGreater(sim.total_absorbed, 10.0)
                self.assertGreater(sim.total_pruned, 0)

                # Invariantes cuánticos de rho al final de la simulación
                rho = sim.brain.rho
                self.assertAlmostEqual(float(np.real(np.trace(rho))), 1.0, places=9)
                self.assertGreaterEqual(float(np.linalg.eigvalsh(rho).real.min()), -1e-9)
                self.assertIsNotNone(sim.brain.last_record)
                self.assertLess(sim.brain.last_record.completeness_error, 1e-10)

                # No debe invadir núcleos fuertemente tóxicos
                severe_tox_cells = int(np.sum(sim.alive & (sim.toxins > 0.65)))
                self.assertEqual(severe_tox_cells, 0)

    def test_render_helpers_shapes_and_ppm(self) -> None:
        sim = MyceliumSimulation(width=80, height=60, scenario="forrajeo", seed=1)
        for _ in range(10):
            sim.step()
        rgb = sim.render_rgb(show_lamp=True)
        self.assertEqual(rgb.shape, (60, 80, 3))
        self.assertEqual(rgb.dtype, np.uint8)

        ppm = _rgb_to_ppm_bytes(rgb)
        self.assertTrue(ppm.startswith(b"P6\n80 60\n255\n"))

        rho_rgb = render_rho_heatmap_rgb(sim.brain.rho, cell_px=5)
        self.assertEqual(rho_rgb.shape, (24 * 5, 24 * 5, 3))
        self.assertEqual(rho_rgb.dtype, np.uint8)


if __name__ == "__main__":
    unittest.main()
