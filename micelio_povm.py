"""
Simulación de hongo de Micelio unicelular gobernado por Inferencia Activa
y actualización de estado mediante operadores POVM (Positive Operator-Valued Measure).

Ecuación central implementada:
    rho' = (M_m @ rho @ M_m^dagger) / Tr(M_m^dagger @ M_m @ rho)

Arquitectura:
  1. POVMQuantumBrain:
     - Mantiene la matriz de densidad interna `rho` (hermítica, semidefinida positiva,
       Tr(rho) = 1) sobre una base espacial de K = gx * gy campos receptivos.
     - Construye un conjunto completo de operadores de medición/atención {M_m}
       ("la lámpara") que cumplen exactamente sum_m (M_m^dagger @ M_m) = I:
         * nutrientes: ilumina focos de alimento y acoplamientos coherentes entre ellos.
         * explorar  : ilumina la frontera de crecimiento libre y no explorada.
         * evitar    : excluye zonas tóxicas/hostiles fuera de la traza.
         * conservar : concentra recursos en venas troncales cuando la energía baja.
     - Actualiza `rho` con la ecuación exacta de Lüders / Bayes cuántico y evoluciona
       coherencias mediante transporte unitario a lo largo de las hifas conectadas.
     - Proyecta el campo de atención cuántica Phi_rho(x, y) = <phi(x,y)|rho|phi(x,y)>
       sobre cada píxel del sustrato.

  2. MyceliumSimulation:
     - Organismo unicelular en rejilla de píxeles: cada píxel vivo es una célula
       conectada físicamente al resto del micelio (invariante estricto de 1 sola
       componente 8-conexa garantizado mediante tabla de puntos simples + apertura
       segura de bucles redundantes).
     - Crecimiento filamentoso realista con inhibición lateral 5x5, dominancia apical,
       ramificación dicotómica por superávit energético, anastomosis sobre nutrientes,
       refuerzo vascular por flujo citoplasmático y poda con reciclaje de recursos.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from adaptive_algorithms import HybridCognitiveController, CHANNELS


# Vecindad 8-conexa en sentido horario alrededor de (y, x):
#   0:(-1,-1)  1:(-1, 0)  2:(-1,+1)
#   7:( 0,-1)             3:( 0,+1)
#   6:(+1,-1)  5:(+1, 0)  4:(+1,+1)
NEIGHBORS_8: Tuple[Tuple[int, int], ...] = (
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, 1),
    (1, 1),
    (1, 0),
    (1, -1),
    (0, -1),
)


def _build_simple_point_lut() -> np.ndarray:
    """
    Construye una tabla de 256 entradas para verificar en O(1) si eliminar un píxel
    preserva la 8-conectividad global del organismo unicelular.

    Teorema de topología digital:
    Si el conjunto F de vecinos vivos en la vecindad 8-conexa de p es no vacío y
    forma exactamente una componente 8-conexa dentro del anillo de 8 vecinos,
    entonces eliminar p nunca puede desconectar el organismo.
    """
    lut = np.zeros(256, dtype=bool)
    coords = NEIGHBORS_8
    for mask in range(1, 256):
        present = [i for i in range(8) if (mask >> i) & 1]
        if len(present) == 1:
            lut[mask] = True
            continue
        visited = {present[0]}
        q = deque([present[0]])
        while q:
            cur = q.popleft()
            cy, cx = coords[cur]
            for nxt in present:
                if nxt in visited:
                    continue
                ny, nx = coords[nxt]
                if max(abs(cy - ny), abs(cx - nx)) <= 1:
                    visited.add(nxt)
                    q.append(nxt)
        lut[mask] = len(visited) == len(present)
    return lut


SIMPLE_POINT_LUT: np.ndarray = _build_simple_point_lut()

POVM_CHANNELS: Tuple[str, ...] = (
    "nutrientes",
    "explorar",
    "evitar",
    "conservar",
    "sombra",
)


@dataclass
class POVMUpdateRecord:
    """Telemetría exacta de la última actualización POVM."""

    outcome: str
    born_probs: Dict[str, float]
    trace_denominator: float
    surprise: float
    von_neumann_entropy: float
    purity: float
    coherence_l1: float
    completeness_error: float
    policy_probs: Optional[Dict[str, float]] = None
    decision_scores: Optional[Dict[str, float]] = None
    confidence: float = 0.5
    prediction_error: float = 0.0
    anomaly: float = 0.0
    temperature: float = 0.75


class POVMQuantumBrain:
    """
    Núcleo decisor de Inferencia Activa Cuántica para el micelio unicelular.

    Implementa exactamente:
        rho' = (M_m @ rho @ M_m^dagger) / Tr(M_m^dagger @ M_m @ rho)
    con completitud exacta sum_m (M_m^dagger @ M_m) = I.
    """

    def __init__(
        self,
        width: int,
        height: int,
        grid_x: int = 6,
        grid_y: int = 4,
        seed: int = 42,
        selection_mode: str = "hybrid",
    ) -> None:
        if selection_mode not in ("hybrid", "born"):
            raise ValueError("selection_mode debe ser 'hybrid' o 'born'")
        self.selection_mode = selection_mode
        self.width = width
        self.height = height
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.dim = grid_x * grid_y
        self.rng = np.random.default_rng(seed)
        self.controller = HybridCognitiveController(self.dim, seed=seed + 101)
        self.last_prediction_error = 0.0
        self.feedback_pending = False

        # Centros espaciales de los K modos base |k>
        xs = (np.arange(grid_x, dtype=np.float64) + 0.5) * (width / grid_x)
        ys = (np.arange(grid_y, dtype=np.float64) + 0.5) * (height / grid_y)
        cx, cy = np.meshgrid(xs, ys)
        self.centers_x = cx.ravel()
        self.centers_y = cy.ravel()

        # Matriz de adyacencia entre sectores espaciales (para coherencia y transporte unitario)
        dx = self.centers_x[:, None] - self.centers_x[None, :]
        dy = self.centers_y[:, None] - self.centers_y[None, :]
        dist = np.hypot(dx, dy)
        cell_scale = float(np.hypot(width / grid_x, height / grid_y))
        adj = np.exp(-0.5 * (dist / (0.82 * cell_scale)) ** 2)
        np.fill_diagonal(adj, 0.0)
        row_sums = adj.sum(axis=1, keepdims=True)
        self.sector_adj = adj / np.maximum(row_sums, 1e-12)

        # Campos receptivos Gaussianos normalizados psi_k(y, x), sum_k psi_k = 1
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
        sigma_x = (width / grid_x) * 0.64
        sigma_y = (height / grid_y) * 0.64
        psi = np.empty((self.dim, height, width), dtype=np.float64)
        for k in range(self.dim):
            psi[k] = np.exp(
                -0.5 * ((xx - self.centers_x[k]) / sigma_x) ** 2
                -0.5 * ((yy - self.centers_y[k]) / sigma_y) ** 2
            )
        psi /= np.maximum(psi.sum(axis=0, keepdims=True), 1e-12)
        self.psi = psi.astype(np.float32)  # (K, H, W)
        # Amplitud de estado local |phi(x, y)> con <phi|phi> = 1
        self.phi_flat = np.sqrt(psi.reshape(self.dim, -1)).astype(np.float32)  # (K, H*W)
        self.psi_flat = psi.reshape(self.dim, -1).astype(np.float32)

        self._grid_xx = xx.astype(np.float32)
        self._grid_yy = yy.astype(np.float32)

        # Estado cuántico interno rho (matriz de densidad compleja K x K)
        self.rho: np.ndarray = np.eye(self.dim, dtype=np.complex128) / self.dim
        self.last_operators: Dict[str, np.ndarray] = {}
        self.last_record: Optional[POVMUpdateRecord] = None
        self.attention_map: np.ndarray = np.full(
            (height, width), 1.0 / self.dim, dtype=np.float32
        )

        self.reset_centered(width / 2.0, height / 2.0)

    def reset_centered(self, x0: float, y0: float) -> None:
        """
        Inicializa rho como un estado coherente isotrópico suave centrado en la espora,
        permitiendo irradiar en todas direcciones antes de colapsar hacia focos reales.
        """
        d2 = (self.centers_x - x0) ** 2 + (self.centers_y - y0) ** 2
        scale = float((self.width / self.grid_x) ** 2 + (self.height / self.grid_y) ** 2)
        amp = np.exp(-0.28 * d2 / max(scale, 1.0)) + 0.25
        ket = (amp / np.linalg.norm(amp)).astype(np.complex128)
        pure = np.outer(ket, ket.conj())
        maximally_mixed = np.eye(self.dim, dtype=np.complex128) / self.dim
        self.rho = 0.55 * pure + 0.45 * maximally_mixed
        self.rho = self._sanitize_density_matrix(self.rho)
        self.last_operators = {}
        self.last_record = None
        self.attention_map = self.project_attention_field()

    @staticmethod
    def _sanitize_density_matrix(mat: np.ndarray) -> np.ndarray:
        """Garantiza hermítico exacto, autovalores >= 0 y Tr(rho) = 1."""
        herm = 0.5 * (mat + mat.conj().T)
        eigvals, eigvecs = np.linalg.eigh(herm)
        eigvals = np.maximum(eigvals.real, 0.0)
        total = float(eigvals.sum())
        if total <= 1e-15:
            return np.eye(mat.shape[0], dtype=np.complex128) / mat.shape[0]
        eigvals /= total
        clean = (eigvecs * eigvals) @ eigvecs.conj().T
        return 0.5 * (clean + clean.conj().T)

    @staticmethod
    def _hermitian_sqrt_inv(mat: np.ndarray) -> np.ndarray:
        """Calcula S^{-1/2} para una matriz hermítica estrictamente definida positiva."""
        herm = 0.5 * (mat + mat.conj().T)
        eigvals, eigvecs = np.linalg.eigh(herm)
        eigvals = np.maximum(eigvals.real, 1e-12)
        return (eigvecs * (1.0 / np.sqrt(eigvals))) @ eigvecs.conj().T

    @staticmethod
    def _hermitian_sqrt(mat: np.ndarray) -> np.ndarray:
        """Calcula E^{1/2} para una matriz hermítica semidefinida positiva."""
        herm = 0.5 * (mat + mat.conj().T)
        eigvals, eigvecs = np.linalg.eigh(herm)
        eigvals = np.maximum(eigvals.real, 0.0)
        return (eigvecs * np.sqrt(eigvals)) @ eigvecs.conj().T

    @staticmethod
    def _unitary_from_hermitian(hamiltonian: np.ndarray, dt: float) -> np.ndarray:
        """Calcula U = exp(-i * dt * H) de manera exacta mediante autodescomposición."""
        herm = 0.5 * (hamiltonian + hamiltonian.conj().T)
        eigvals, eigvecs = np.linalg.eigh(herm)
        phases = np.exp(-1j * dt * eigvals.real)
        return (eigvecs * phases) @ eigvecs.conj().T

    def _build_evidence_matrix(
        self,
        weights: np.ndarray,
        coupling_strength: float,
        phase_bias: float = 0.0,
        eps: float = 0.03,
    ) -> np.ndarray:
        """
        Construye una matriz de evidencia A_m hermítica estrictamente definida positiva
        (A_m = L_m^dagger @ L_m + eps * I) con acoplamientos fuera de la diagonal que
        preservan coherencia entre sectores vecinos y sitios co-activados.
        """
        w = np.maximum(np.asarray(weights, dtype=np.float64), 0.0)
        root_w = np.sqrt(w)
        phase_mat = np.exp(1j * phase_bias * (self.sector_adj - self.sector_adj.T))
        coupling = coupling_strength * (self.sector_adj * phase_mat)
        l_mat = (root_w[:, None]) * (
            np.eye(self.dim, dtype=np.complex128) + coupling
        )
        a_mat = l_mat.conj().T @ l_mat + eps * np.eye(self.dim, dtype=np.complex128)
        return 0.5 * (a_mat + a_mat.conj().T)

    def build_povm(
        self,
        nut_sense: np.ndarray,
        tox_sense: np.ndarray,
        frontier_sense: np.ndarray,
        vein_sense: np.ndarray,
        energy_ratio: float,
    ) -> Dict[str, np.ndarray]:
        """
        Construye un conjunto completo de operadores POVM {M_m} tales que:
            sum_m (M_m^dagger @ M_m) = I

        Cada operador M_m = U_m @ E_m^{1/2} actúa como una 'lámpara' de atención:
        filtra los sectores relevantes y deja el subespacio tóxico o estéril
        (absorbido por el complemento `sombra`) fuera de la traza del nuevo estado.
        """
        nut_max = float(np.max(nut_sense))
        tox_max = float(np.max(tox_sense))
        front_max = float(np.max(frontier_sense))
        vein_max = float(np.max(vein_sense))

        nut_norm = nut_sense / max(nut_max, 1e-6) if nut_max > 1e-4 else np.zeros(self.dim)
        tox_norm = tox_sense / max(tox_max, 1e-6) if tox_max > 1e-4 else np.zeros(self.dim)
        front_norm = (
            frontier_sense / max(front_max, 1e-6)
            if front_max > 1e-4
            else np.ones(self.dim) / self.dim
        )
        vein_norm = (
            vein_sense / max(vein_max, 1e-6)
            if vein_max > 1e-4
            else np.ones(self.dim) / self.dim
        )

        # 1) Operador M_nutrientes: ilumina focos de alimento y sus corredores coherentes
        nut_intensity = float(np.tanh(6.5 * nut_max))
        nut_gain = 0.50 + 7.2 * nut_intensity
        nut_bridge = 0.45 * (self.sector_adj @ nut_norm)
        w_nut = nut_gain * (0.015 + 3.5 * (nut_norm ** 1.25) + 0.95 * nut_bridge) * (
            1.0 - 0.94 * tox_norm
        )
        w_nut = np.maximum(w_nut, 0.008)

        a_nut = self._build_evidence_matrix(
            w_nut, coupling_strength=0.44, phase_bias=0.18, eps=0.012
        )
        # Coherencia explícita entre múltiples focos activos de alimento
        active_nut_sites = nut_norm > 0.20
        if int(np.sum(active_nut_sites)) >= 2:
            coh_vec = (nut_norm * active_nut_sites).astype(np.complex128)
            coh_norm = np.linalg.norm(coh_vec)
            if coh_norm > 1e-8:
                coh_vec /= coh_norm
                a_nut = a_nut + (1.25 * nut_gain) * np.outer(coh_vec, coh_vec.conj())

        # 2) Operador M_explorar: ilumina fronteras vírgenes; crece con superávit energético
        surplus = float(np.clip(energy_ratio - 0.55, 0.0, 1.8))
        explore_drive = (2.1 + 3.2 * surplus) / (1.0 + 0.95 * nut_intensity)
        w_exp = explore_drive * (0.04 + 2.8 * (front_norm ** 1.2)) * (1.0 - 0.95 * tox_norm)
        w_exp = np.maximum(w_exp, 0.01)
        a_exp = self._build_evidence_matrix(
            w_exp, coupling_strength=0.38, phase_bias=-0.14, eps=0.018
        )

        # 3) Operador M_evitar: lámpara segura que excluye radicalmente sectores tóxicos
        tox_intensity = float(np.tanh(7.0 * tox_max))
        avoid_drive = 0.35 + 6.5 * tox_intensity
        safe_mask = np.clip(1.0 - 0.99 * (tox_norm ** 0.7), 0.002, 1.0)
        w_av = avoid_drive * safe_mask * (0.40 + 0.60 * (0.55 * front_norm + 0.45 * vein_norm))
        a_av = self._build_evidence_matrix(
            w_av, coupling_strength=0.18, phase_bias=0.08, eps=0.004
        )

        # 4) Operador M_conservar: protege venas principales cuando la energía media cae
        scarcity = float(np.clip(0.95 - energy_ratio, 0.0, 1.0))
        conserve_drive = 0.28 + 6.2 * (scarcity ** 1.5)
        w_con = conserve_drive * (0.03 + 2.6 * vein_norm + 1.3 * nut_norm) * (
            1.0 - 0.92 * tox_norm
        )
        w_con = np.maximum(w_con, 0.01)
        a_con = self._build_evidence_matrix(
            w_con, coupling_strength=0.30, phase_bias=0.0, eps=0.012
        )

        # 5) Operador M_sombra: complemento del POVM ("lo que queda fuera de la lámpara").
        # Absorbe el subespacio tóxico y estéril en S = sum_m A_m para que las lámparas
        # activas expulsen realmente las toxinas fuera de la traza de rho'.
        barren = np.clip(1.0 - np.maximum(nut_norm, 0.7 * front_norm), 0.05, 1.0)
        w_shadow = 0.06 * barren + (4.5 * tox_intensity + 0.35) * (tox_norm ** 0.85)
        a_shadow = np.diag((w_shadow + 0.01).astype(np.complex128))

        evidences = {
            "nutrientes": a_nut,
            "explorar": a_exp,
            "evitar": a_av,
            "conservar": a_con,
            "sombra": a_shadow,
        }

        # Normalización POVM exacta: E_m = S^{-1/2} A_m S^{-1/2} => sum_m E_m = I
        total_s = a_nut + a_exp + a_av + a_con + a_shadow
        inv_sqrt_s = self._hermitian_sqrt_inv(total_s)

        operators: Dict[str, np.ndarray] = {}
        channel_weights = {
            "nutrientes": w_nut,
            "explorar": w_exp,
            "evitar": w_av,
            "conservar": w_con,
            "sombra": w_shadow,
        }
        for name in POVM_CHANNELS:
            e_m = inv_sqrt_s @ evidences[name] @ inv_sqrt_s
            e_m = 0.5 * (e_m + e_m.conj().T)
            sqrt_e = self._hermitian_sqrt(e_m)

            if name == "sombra":
                operators[name] = sqrt_e
            else:
                wm = channel_weights[name]
                grad_antisym = (wm[:, None] - wm[None, :]) * self.sector_adj
                h_m = 1j * 0.26 * grad_antisym
                u_m = self._unitary_from_hermitian(h_m, dt=0.18)
                operators[name] = u_m @ sqrt_e

        return operators

    def apply_povm_update(
        self,
        rho: np.ndarray,
        operator_m: np.ndarray,
    ) -> Tuple[np.ndarray, float]:
        """
        Aplica la ecuación exacta de la imagen:
            rho' = (M_m @ rho @ M_m^dagger) / Tr(M_m^dagger @ M_m @ rho)

        Retorna (rho_prime, tr_denom).
        """
        m_dag = operator_m.conj().T
        denom = float(np.real(np.trace(m_dag @ operator_m @ rho)))
        denom = max(denom, 1e-12)
        numerator = operator_m @ rho @ m_dag
        rho_prime = numerator / denom
        rho_prime = self._sanitize_density_matrix(rho_prime)
        return rho_prime, denom

    def step(
        self,
        nut_sense: np.ndarray,
        tox_sense: np.ndarray,
        frontier_sense: np.ndarray,
        vein_sense: np.ndarray,
        sector_connectivity: np.ndarray,
        energy_ratio: float,
    ) -> POVMUpdateRecord:
        """
        Ejecuta un ciclo cognitivo completo:
          1. Construye el POVM {M_m} con completitud sum_m M_m^dagger M_m = I.
          2. Evalúa las probabilidades de Born p(m) = Tr(M_m^dagger M_m rho).
          3. Selecciona la lámpara activa m según Inferencia Activa / regla de Born.
          4. Actualiza rho' = (M_m rho M_m^dagger) / Tr(M_m^dagger M_m rho).
          5. Aplica transporte unitario citoplasmático U rho' U^dagger + ligera
             depolarización exploratoria para reabrir la lámpara al agotarse un foco.
        """
        operators = self.build_povm(
            nut_sense=nut_sense,
            tox_sense=tox_sense,
            frontier_sense=frontier_sense,
            vein_sense=vein_sense,
            energy_ratio=energy_ratio,
        )
        self.last_operators = operators
        self.feedback_pending = self.selection_mode == "hybrid"

        completeness_sum = np.zeros((self.dim, self.dim), dtype=np.complex128)
        born_probs: Dict[str, float] = {}
        for name in POVM_CHANNELS:
            m_op = operators[name]
            e_m = m_op.conj().T @ m_op
            completeness_sum += e_m
            prob = float(np.real(np.trace(e_m @ self.rho)))
            born_probs[name] = max(prob, 1e-12)

        completeness_error = float(
            np.linalg.norm(
                completeness_sum - np.eye(self.dim, dtype=np.complex128),
                ord="fro",
            )
        )

        p_vec = np.array([born_probs[k] for k in POVM_CHANNELS], dtype=np.float64)
        p_vec /= p_vec.sum()
        for idx, name in enumerate(POVM_CHANNELS):
            born_probs[name] = float(p_vec[idx])

        # Política híbrida: Born se conserva intacta como distribución física formal;
        # ACO, Physarum, Active Inference aproximada y AIS generan una política separada.
        policy_probs: Dict[str, float]
        decision_scores: Dict[str, float] = {}
        confidence = 0.5
        anomaly = 0.0
        temperature = self.controller.temperature
        if self.selection_mode == "hybrid":
            decision = self.controller.decide(
                born_probs=born_probs,
                nutrients=nut_sense,
                toxins=tox_sense,
                frontier=frontier_sense,
                veins=vein_sense,
                energy_ratio=energy_ratio,
                sector_connectivity=sector_connectivity,
            )
            policy_probs = decision.policy_probs
            decision_scores = decision.scores
            confidence = decision.confidence
            anomaly = decision.anomaly
            temperature = decision.temperature
            chosen_name = self.controller.select(decision)
        else:
            active_channels = ("nutrientes", "explorar", "evitar", "conservar")
            active_p = np.array([born_probs[k] for k in active_channels], dtype=np.float64)
            active_p /= max(float(active_p.sum()), 1e-12)
            chosen_name = active_channels[int(self.rng.choice(len(active_channels), p=active_p))]
            policy_probs = {k: float(active_p[i]) for i, k in enumerate(active_channels)}

        # === ECUACIÓN CENTRAL: rho' = (M_m rho M_m^dagger) / Tr(M_m^dagger M_m rho) ===
        rho_post, denom = self.apply_povm_update(self.rho, operators[chosen_name])
        surprise = float(-np.log(max(born_probs[chosen_name], 1e-12)))

        # Evolución unitaria a través de la conectividad real de hifas del micelio
        h_hypha = 0.18 * (
            0.5 * (sector_connectivity + sector_connectivity.T)
        ).astype(np.complex128)
        u_cyto = self._unitary_from_hermitian(h_hypha, dt=0.24)
        rho_evolved = u_cyto @ rho_post @ u_cyto.conj().T

        # Canal exploratorio suave para reabrir la atención hacia fronteras libres
        tox_max = max(float(tox_sense.max()), 1e-6)
        front_w = np.maximum(frontier_sense, 0.0) + 0.05
        front_w = front_w * np.clip(1.0 - 0.92 * tox_sense / tox_max, 0.02, 1.0)
        front_w /= max(float(front_w.sum()), 1e-12)
        rho_frontier = np.diag(front_w.astype(np.complex128))
        eta = 0.045 if chosen_name != "explorar" else 0.085
        self.rho = self._sanitize_density_matrix(
            (1.0 - eta) * rho_evolved + eta * rho_frontier
        )

        eigvals = np.linalg.eigvalsh(self.rho).real
        eigvals_pos = eigvals[eigvals > 1e-12]
        entropy = float(-np.sum(eigvals_pos * np.log(eigvals_pos)))
        purity = float(np.real(np.trace(self.rho @ self.rho)))
        off_diag = np.abs(self.rho) - np.diag(np.abs(np.diag(self.rho)))
        coherence_l1 = float(np.sum(off_diag))

        self.attention_map = self.project_attention_field()

        record = POVMUpdateRecord(
            outcome=chosen_name,
            born_probs=born_probs,
            trace_denominator=denom,
            surprise=surprise,
            von_neumann_entropy=entropy,
            purity=purity,
            coherence_l1=coherence_l1,
            completeness_error=completeness_error,
            policy_probs=policy_probs,
            decision_scores=decision_scores,
            confidence=confidence,
            prediction_error=self.last_prediction_error,
            anomaly=anomaly,
            temperature=temperature,
        )
        self.last_record = record
        return record

    def observe_outcome(self, reward: float) -> float:
        """Entrega al controlador una recompensa observada (proxy 0..1) del simulador."""
        if self.selection_mode != "hybrid" or not self.feedback_pending:
            return 0.0
        self.feedback_pending = False
        self.last_prediction_error = self.controller.feedback(reward)
        if self.last_record is not None:
            self.last_record.prediction_error = self.last_prediction_error
            self.last_record.confidence = self.controller.metrics.confidence
        return self.last_prediction_error

    def project_attention_field(self) -> np.ndarray:
        """
        Proyecta la matriz de densidad `rho` sobre cada píxel (x, y) mediante la
        regla de Born continua:
            Phi_rho(x, y) = <phi(x, y) | rho | phi(x, y)>
        más el aporte de puentes coherentes entre pares con alta coherencia |rho_jk|.
        """
        rho_real = self.rho.real.astype(np.float32)
        transformed = rho_real @ self.phi_flat  # (K, H*W)
        born_field = np.sum(self.phi_flat * transformed, axis=0).reshape(
            self.height, self.width
        )
        born_field = np.maximum(born_field, 0.0)

        abs_rho = np.abs(self.rho)
        diag_rho = np.real(np.diag(self.rho))
        bridge_field = np.zeros((self.height, self.width), dtype=np.float32)
        pairs: List[Tuple[float, int, int]] = []
        for j in range(self.dim):
            if diag_rho[j] < 0.03:
                continue
            for k in range(j + 1, self.dim):
                if diag_rho[k] < 0.03:
                    continue
                coh = float(abs_rho[j, k])
                if coh > 0.022:
                    pairs.append((coh, j, k))
        pairs.sort(reverse=True)
        for coh, j, k in pairs[:5]:
            x1, y1 = float(self.centers_x[j]), float(self.centers_y[j])
            x2, y2 = float(self.centers_x[k]), float(self.centers_y[k])
            vx, vy = x2 - x1, y2 - y1
            seg_len2 = vx * vx + vy * vy
            if seg_len2 < 1.0:
                continue
            t = np.clip(
                ((self._grid_xx - x1) * vx + (self._grid_yy - y1) * vy) / seg_len2,
                0.0,
                1.0,
            )
            px = x1 + t * vx
            py = y1 + t * vy
            d2 = (self._grid_xx - px) ** 2 + (self._grid_yy - py) ** 2
            bridge_field += np.float32(0.55 * coh) * np.exp(-d2 / np.float32(80.0))

        field = born_field + bridge_field
        f_max = float(field.max())
        if f_max > 1e-8:
            field = field / f_max
        return field.astype(np.float32)


class MyceliumSimulation:
    """
    Simulador gráfico y físico de hongo de Micelio unicelular.

    Cada píxel con `alive[y, x] == True` representa una célula individual unida
    físicamente al resto del organismo. El hongo gestiona un presupuesto finito de
    energía interna (ATP), transportándola por sus hifas conectadas hacia las zonas
    iluminadas por el cerebro cuántico POVM (`POVMQuantumBrain`).
    """

    def __init__(
        self,
        width: int = 160,
        height: int = 120,
        scenario: str = "forrajeo",
        seed: int = 42,
        povm_interval: int = 3,
        selection_mode: str = "hybrid",
    ) -> None:
        self.width = width
        self.height = height
        self.scenario = scenario
        self.seed = seed
        self.povm_interval = max(1, povm_interval)
        self.selection_mode = selection_mode
        self.rng = np.random.default_rng(seed)

        self.brain = POVMQuantumBrain(
            width=width,
            height=height,
            grid_x=6,
            grid_y=4,
            seed=seed,
            selection_mode=selection_mode,
        )

        # Capas celulares del organismo unicelular
        self.alive = np.zeros((height, width), dtype=bool)
        self.biomass = np.zeros((height, width), dtype=np.float32)
        self.energy = np.zeros((height, width), dtype=np.float32)
        self.flux = np.zeros((height, width), dtype=np.float32)
        self.dir_x = np.zeros((height, width), dtype=np.float32)
        self.dir_y = np.zeros((height, width), dtype=np.float32)
        self.age = np.zeros((height, width), dtype=np.int32)

        # Capas ambientales del sustrato
        self.nutrients = np.zeros((height, width), dtype=np.float32)
        self.odor = np.zeros((height, width), dtype=np.float32)
        self.toxins = np.zeros((height, width), dtype=np.float32)
        self.obstacles = np.zeros((height, width), dtype=bool)
        self.visited = np.zeros((height, width), dtype=np.float32)

        self.core_y = height // 2
        self.core_x = width // 2
        self.spore_reserve = 0.0
        self.tick = 0
        self.total_absorbed = 0.0
        self.total_sprouted = 0
        self.total_pruned = 0
        self.initial_nutrient_mass = 0.0
        self.history: List[Dict[str, float]] = []

        self.reset(scenario=scenario, seed=seed)

    def reset(self, scenario: Optional[str] = None, seed: Optional[int] = None) -> None:
        """Reinicia la placa de Petri, la espora central y el estado cuántico rho."""
        if scenario is not None:
            self.scenario = scenario
        if seed is not None:
            self.seed = seed
        self.rng = np.random.default_rng(self.seed)

        self.alive.fill(False)
        self.biomass.fill(0.0)
        self.energy.fill(0.0)
        self.flux.fill(0.0)
        self.dir_x.fill(0.0)
        self.dir_y.fill(0.0)
        self.age.fill(0)

        self.nutrients.fill(0.0)
        self.odor.fill(0.0)
        self.toxins.fill(0.0)
        self.obstacles.fill(False)
        self.visited.fill(0.0)

        self.tick = 0
        self.total_absorbed = 0.0
        self.total_sprouted = 0
        self.total_pruned = 0
        self.spore_reserve = 130.0
        self.history.clear()

        self._setup_scenario(self.scenario)
        self.initial_nutrient_mass = float(self.nutrients.sum())

        self._spawn_initial_spore(self.core_x, self.core_y)

        # Pre-difundir aroma químico para formar halos realistas alrededor del alimento
        for _ in range(90):
            self._diffuse_odor()

        self.brain.rng = np.random.default_rng(self.seed + 7)
        self.brain.controller = HybridCognitiveController(self.brain.dim, seed=self.seed + 101)
        self.brain.last_prediction_error = 0.0
        self.brain.feedback_pending = False
        self.brain.reset_centered(float(self.core_x), float(self.core_y))
        self._update_povm()

    def _add_disk(
        self,
        layer: np.ndarray,
        cx: float,
        cy: float,
        radius: float,
        peak: float,
        sharpness: float = 1.35,
    ) -> None:
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        dist = np.hypot(xx - cx, yy - cy)
        mask = dist <= radius
        val = peak * np.power(np.maximum(0.0, 1.0 - dist / max(radius, 1e-5)), sharpness)
        layer[mask] = np.maximum(layer[mask], val[mask].astype(np.float32))

    def _add_obstacle_bar(
        self, x0: int, y0: int, x1: int, y1: int, thickness: int = 2
    ) -> None:
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        vx, vy = float(x1 - x0), float(y1 - y0)
        seg_len2 = max(vx * vx + vy * vy, 1.0)
        t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / seg_len2, 0.0, 1.0)
        px = x0 + t * vx
        py = y0 + t * vy
        dist = np.hypot(xx - px, yy - py)
        self.obstacles |= dist <= thickness

    def _setup_scenario(self, scenario: str) -> None:
        w, h = self.width, self.height
        self.core_x = w // 2
        self.core_y = h // 2

        if scenario == "red_vascular":
            # Anillo de 6 colonias nutritivas (experimento tipo red de Tokio)
            for i in range(6):
                ang = i * (2.0 * np.pi / 6.0) + 0.28
                rx = w * 0.20 * np.cos(ang)
                ry = h * 0.23 * np.sin(ang)
                peak = 3.2 if i % 2 == 0 else 2.6
                self._add_disk(
                    self.nutrients, self.core_x + rx, self.core_y + ry, 10.5, peak, 1.2
                )
            # Dos colonias exteriores que invitan a extender la red vascular
            self._add_disk(self.nutrients, w * 0.16, h * 0.22, 10.0, 3.3, 1.2)
            self._add_disk(self.nutrients, w * 0.84, h * 0.78, 10.0, 3.3, 1.2)
            # Dos zonas tóxicas laterales que obligan a arquear los puentes vasculares
            self._add_disk(self.toxins, w * 0.34, h * 0.50, 6.0, 0.95, 1.3)
            self._add_disk(self.toxins, w * 0.66, h * 0.50, 6.0, 0.95, 1.3)

        elif scenario == "laberinto":
            # Espora a la izquierda, atajo bloqueado por toxina, pasajes seguros arriba/abajo
            self.core_x = int(w * 0.22)
            self.core_y = int(h * 0.50)
            self._add_obstacle_bar(int(w * 0.44), int(h * 0.16), int(w * 0.44), int(h * 0.39), 2)
            self._add_obstacle_bar(int(w * 0.44), int(h * 0.61), int(w * 0.44), int(h * 0.84), 2)
            self._add_obstacle_bar(int(w * 0.66), int(h * 0.27), int(w * 0.66), int(h * 0.73), 2)
            self._add_disk(self.toxins, w * 0.45, h * 0.50, 9.5, 1.0, 1.15)
            self._add_disk(self.nutrients, w * 0.31, h * 0.37, 8.0, 2.4, 1.25)
            self._add_disk(self.nutrients, w * 0.31, h * 0.63, 8.0, 2.4, 1.25)
            self._add_disk(self.nutrients, w * 0.49, h * 0.14, 9.0, 2.8, 1.2)
            self._add_disk(self.nutrients, w * 0.49, h * 0.86, 9.0, 2.8, 1.2)
            self._add_disk(self.nutrients, w * 0.78, h * 0.23, 11.5, 3.6, 1.15)
            self._add_disk(self.nutrients, w * 0.78, h * 0.77, 11.5, 3.6, 1.15)

        else:
            # Escenario por defecto "forrajeo": focos distribuidos, toxinas y barreras
            self._add_disk(self.nutrients, w * 0.22, h * 0.25, 11.5, 3.5, 1.2)
            self._add_disk(self.nutrients, w * 0.78, h * 0.73, 11.5, 3.5, 1.2)
            self._add_disk(self.nutrients, w * 0.76, h * 0.24, 9.5, 2.8, 1.25)
            self._add_disk(self.nutrients, w * 0.24, h * 0.76, 9.5, 2.7, 1.25)
            self._add_disk(self.nutrients, w * 0.38, h * 0.42, 7.2, 2.2, 1.3)
            self._add_disk(self.nutrients, w * 0.60, h * 0.59, 7.2, 2.2, 1.3)
            self._add_disk(self.nutrients, w * 0.50, h * 0.15, 8.5, 2.8, 1.25)

            self._add_disk(self.toxins, w * 0.64, h * 0.42, 8.5, 1.0, 1.25)
            self._add_disk(self.toxins, w * 0.36, h * 0.67, 8.0, 0.95, 1.25)

            self._add_obstacle_bar(int(w * 0.57), int(h * 0.22), int(w * 0.64), int(h * 0.31), 2)
            self._add_obstacle_bar(int(w * 0.32), int(h * 0.26), int(w * 0.37), int(h * 0.35), 2)

        self.nutrients[self.obstacles] = 0.0
        self.nutrients[self.toxins > 0.35] = 0.0
        self.toxins[self.obstacles] = 0.0

    def _spawn_initial_spore(self, cx: int, cy: int) -> None:
        """Coloca el núcleo de la espora y 6 hifas germinales radiales conectadas."""
        self.obstacles[
            max(0, cy - 3):min(self.height, cy + 4),
            max(0, cx - 3):min(self.width, cx + 4),
        ] = False
        self.alive[cy, cx] = True
        self.biomass[cy, cx] = 0.95
        self.energy[cy, cx] = 2.4
        self.visited[cy, cx] = 1.0

        # 6 hifas radiales separadas para iniciar crecimiento arboriforme
        sprout_dirs = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)]
        for dy, dx in sprout_dirs:
            for step in (1, 2, 3):
                ny, nx = cy + dy * step, cx + dx * step
                if 1 <= ny < self.height - 1 and 1 <= nx < self.width - 1:
                    self.alive[ny, nx] = True
                    self.biomass[ny, nx] = max(0.38, 0.78 - 0.14 * step)
                    self.energy[ny, nx] = max(1.35, 2.0 - 0.20 * step)
                    norm = float(np.hypot(dx, dy))
                    self.dir_x[ny, nx] = dx / norm
                    self.dir_y[ny, nx] = dy / norm
                    self.visited[ny, nx] = 1.0

    def add_nutrient_patch(
        self, x: int, y: int, radius: float = 9.5, peak: float = 3.2
    ) -> None:
        """Permite al usuario inyectar un foco de nutrientes en tiempo real."""
        self._add_disk(self.nutrients, float(x), float(y), radius, peak, 1.2)
        self.nutrients[self.obstacles] = 0.0
        self.toxins[self.nutrients > 0.3] *= 0.15
        for _ in range(20):
            self._diffuse_odor()

    def add_toxin_patch(
        self, x: int, y: int, radius: float = 8.5, peak: float = 1.0
    ) -> None:
        """Permite al usuario colocar una zona tóxica en tiempo real."""
        self._add_disk(self.toxins, float(x), float(y), radius, peak, 1.25)
        self.toxins[self.obstacles] = 0.0
        self.nutrients[self.toxins > 0.3] *= 0.1

    def add_obstacle_disk(self, x: int, y: int, radius: float = 4.5) -> None:
        """Coloca un obstáculo físico sin cortar células ya vivas."""
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        mask = (np.hypot(xx - x, yy - y) <= radius) & (~self.alive)
        self.obstacles |= mask
        self.nutrients[self.obstacles] = 0.0
        self.odor[self.obstacles] = 0.0

    def _diffuse_odor(self) -> None:
        """Difusión química de largo alcance del aroma de nutrientes bloqueada por muros."""
        o = self.odor
        padded = np.pad(o, 1, mode="edge")
        avg = 0.25 * (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )
        o_new = 0.986 * (0.28 * o + 0.72 * avg) + 0.065 * np.minimum(self.nutrients, 2.5)
        o_new[self.obstacles] = 0.0
        self.odor = np.clip(o_new, 0.0, 2.5).astype(np.float32)

    def _count_alive_neighbors8(self) -> np.ndarray:
        """Cuenta vecinos vivos 8-conexos para cada píxel del mapa."""
        a = self.alive.astype(np.int8)
        p = np.pad(a, 1, mode="constant", constant_values=0)
        return (
            p[:-2, :-2]
            + p[:-2, 1:-1]
            + p[:-2, 2:]
            + p[1:-1, :-2]
            + p[1:-1, 2:]
            + p[2:, :-2]
            + p[2:, 1:-1]
            + p[2:, 2:]
        )

    def _count_alive_window5(self) -> np.ndarray:
        """
        Cuenta células vivas en una ventana 5x5 centrada en cada píxel.
        Permite inhibición lateral para formar hifas filamentosas y arboriformes
        en lugar de bloques sólidos.
        """
        a = self.alive.astype(np.int16)
        # Suma separable 5x5 en O(H*W)
        p_h = np.pad(a, ((0, 0), (2, 2)), mode="constant")
        row_sum = (
            p_h[:, :-4] + p_h[:, 1:-3] + p_h[:, 2:-2] + p_h[:, 3:-1] + p_h[:, 4:]
        )
        p_v = np.pad(row_sum, ((2, 2), (0, 0)), mode="constant")
        return (
            p_v[:-4, :] + p_v[1:-3, :] + p_v[2:-2, :] + p_v[3:-1, :] + p_v[4:, :]
        )

    def _sense_for_povm(
        self,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Extrae vectores sensoriales por sector espacial exclusivamente desde las
        células vivas del micelio y su entorno inmediato (sin omnisciencia global).
        """
        n_alive = self._count_alive_neighbors8()
        halo = self.alive | (n_alive > 0)
        frontier_pixels = (~self.alive) & (~self.obstacles) & (n_alive > 0)

        # Solo nutrientes realmente cosechables + aroma significativo en las puntas
        active_nut = np.where(self.nutrients > 0.08, np.minimum(self.nutrients, 2.5), 0.0)
        nut_signal_map = np.zeros((self.height, self.width), dtype=np.float32)
        nut_signal_map[halo] = (
            1.65 * active_nut[halo]
            + 0.90 * np.maximum(self.odor[halo] - 0.09, 0.0)
        )

        tox_signal_map = np.zeros((self.height, self.width), dtype=np.float32)
        tox_signal_map[halo] = self.toxins[halo]

        # Frontera prioriza zonas aún no visitadas para impulsar la exploración radial
        frontier_map = np.zeros((self.height, self.width), dtype=np.float32)
        novelty = np.clip(1.0 - 0.85 * self.visited, 0.08, 1.0)
        frontier_map[frontier_pixels] = novelty[frontier_pixels] * np.clip(
            1.0 - self.toxins[frontier_pixels], 0.0, 1.0
        )

        vein_map = (
            self.biomass * (0.35 + 0.65 * np.tanh(3.2 * self.flux))
        ).astype(np.float32)

        psi_f = self.brain.psi_flat  # (K, H*W)
        psi_norm = np.maximum(psi_f.sum(axis=1), 1e-6)

        nut_sense = (psi_f @ nut_signal_map.ravel()) / psi_norm
        tox_sense = (psi_f @ tox_signal_map.ravel()) / psi_norm
        frontier_sense = (psi_f @ frontier_map.ravel()) / psi_norm
        vein_sense = (psi_f @ vein_map.ravel()) / psi_norm

        sector_mass = (psi_f @ self.biomass.ravel()) / psi_norm
        mass_norm = sector_mass / max(float(sector_mass.max()), 1e-6)
        sector_conn = self.brain.sector_adj * np.sqrt(
            np.outer(mass_norm, mass_norm) + 1e-8
        )

        return nut_sense, tox_sense, frontier_sense, vein_sense, sector_conn

    def _update_povm(self) -> None:
        nut_s, tox_s, front_s, vein_s, conn = self._sense_for_povm()
        alive_count = max(int(self.alive.sum()), 1)
        mean_energy = float(self.energy[self.alive].sum()) / alive_count
        energy_ratio = mean_energy / 0.58
        self.brain.step(
            nut_sense=nut_s,
            tox_sense=tox_s,
            frontier_sense=front_s,
            vein_sense=vein_s,
            sector_connectivity=conn,
            energy_ratio=energy_ratio,
        )

    def _cytoplasmic_transport(self, substeps: int = 4) -> None:
        """
        Transporte citoplasmático activo (streaming) de ATP exclusivamente entre
        píxeles vivos conectados, impulsado por presión interna + gradiente de Phi_rho.
        """
        phi = self.brain.attention_map
        b = self.biomass
        a = self.alive
        h, w = self.height, self.width

        dir_pairs = (
            (0, 1, 1.0),
            (1, 0, 1.0),
            (1, 1, 0.7071),
            (1, -1, 0.7071),
        )

        accum_flux = np.zeros_like(self.flux)
        e = self.energy
        for _ in range(substeps):
            delta_e = np.zeros_like(e)
            for dy, dx, weight in dir_pairs:
                y0_u = max(0, -dy)
                y1_u = h - max(0, dy)
                x0_u = max(0, -dx)
                x1_u = w - max(0, dx)

                y0_v = y0_u + dy
                y1_v = y1_u + dy
                x0_v = x0_u + dx
                x1_v = x1_u + dx

                both_alive = a[y0_u:y1_u, x0_u:x1_u] & a[y0_v:y1_v, x0_v:x1_v]
                if not np.any(both_alive):
                    continue

                eu = e[y0_u:y1_u, x0_u:x1_u]
                ev = e[y0_v:y1_v, x0_v:x1_v]
                bu = b[y0_u:y1_u, x0_u:x1_u]
                bv = b[y0_v:y1_v, x0_v:x1_v]
                pu = phi[y0_u:y1_u, x0_u:x1_u]
                pv = phi[y0_v:y1_v, x0_v:x1_v]

                conductance = (0.19 * weight) * (0.28 + 0.72 * 0.5 * (bu + bv))
                diff_flow = eu - ev
                lamp_grad = pv - pu
                active_drift = np.where(
                    lamp_grad >= 0.0,
                    0.50 * eu * lamp_grad,
                    0.50 * ev * lamp_grad,
                )
                flow = conductance * (diff_flow + active_drift)
                flow = np.clip(flow, -0.22 * ev, 0.22 * eu)
                flow = np.where(both_alive, flow, 0.0)

                delta_e[y0_u:y1_u, x0_u:x1_u] -= flow
                delta_e[y0_v:y1_v, x0_v:x1_v] += flow

                abs_flow = np.abs(flow)
                accum_flux[y0_u:y1_u, x0_u:x1_u] += abs_flow
                accum_flux[y0_v:y1_v, x0_v:x1_v] += abs_flow

            e = np.where(a, np.clip(e + delta_e, 0.0, 2.8), 0.0).astype(np.float32)

        self.energy = e
        self.flux = np.where(
            a,
            0.84 * self.flux + 0.16 * np.minimum(accum_flux * 4.2, 2.4),
            0.0,
        ).astype(np.float32)

    def _grow_hyphae(self) -> int:
        """
        Crece hifas filamentosas con inhibición lateral 5x5 y dominancia apical:
          - Fuera del alimento: filamentos delgados separados que alcanzan largas
            distancias con ramificación dicotómica elegante.
          - Sobre parches de nutrientes: red fina de alimentación para maximizar
            absorción de recursos.
          - Anastomosis (fusión de puntas) permitida cuando se encuentran ramas
            en corredores ricos o iluminados por coherencia POVM.
        """
        n_alive8 = self._count_alive_neighbors8()
        n_win5 = self._count_alive_window5()

        candidates_mask = (
            (~self.alive)
            & (~self.obstacles)
            & (n_alive8 >= 1)
            & (n_alive8 <= 2)
            & (self.toxins < 0.42)
        )
        candidates_mask[0, :] = False
        candidates_mask[-1, :] = False
        candidates_mask[:, 0] = False
        candidates_mask[:, -1] = False

        cand_ys, cand_xs = np.nonzero(candidates_mask)
        if len(cand_ys) == 0:
            return 0

        phi = self.brain.attention_map
        alive_count = int(self.alive.sum())
        total_energy = float(self.energy[self.alive].sum())
        growth_budget = int(np.clip(7 + total_energy * 0.025, 7, 26))
        if alive_count > 2200:
            growth_budget = max(5, growth_budget // 2)

        scored: List[Tuple[float, int, int, int, int, float, float]] = []
        rng = self.rng
        noise_arr = rng.normal(0.0, 0.11, size=len(cand_ys))

        for idx in range(len(cand_ys)):
            y = int(cand_ys[idx])
            x = int(cand_xs[idx])
            n8 = int(n_alive8[y, x])
            w5 = int(n_win5[y, x])
            nut_here = float(self.nutrients[y, x])

            # Inhibición lateral 5x5: evita tapetes densos y crea filamentos largos
            max_w5 = 9 if nut_here >= 0.25 else 4
            if w5 > max_w5:
                continue
            if n8 >= 2 and nut_here < 0.20 and w5 > 3:
                continue

            best_parent_score = -1e9
            best_py, best_px = -1, -1
            best_dx, best_dy = 0.0, 0.0
            best_align = 0.0
            best_is_tip = False

            for dy, dx in NEIGHBORS_8:
                py, px = y + dy, x + dx
                if not self.alive[py, px]:
                    continue
                pe = float(self.energy[py, px])
                if pe < 0.24:
                    continue

                parent_deg = int(n_alive8[py, px])
                is_tip = parent_deg <= 1
                # Permitir brote lateral (bifurcación) solo si hay buen superávit energético
                if not is_tip and pe < 0.56 and nut_here < 0.25:
                    continue
                if parent_deg >= 3 and nut_here < 0.30:
                    continue

                step_dx = float(-dx)
                step_dy = float(-dy)
                step_norm = float(np.hypot(step_dx, step_dy))
                ux, uy = step_dx / step_norm, step_dy / step_norm

                pdx = float(self.dir_x[py, px])
                pdy = float(self.dir_y[py, px])
                if pdx == 0.0 and pdy == 0.0:
                    align = 0.65
                else:
                    align = pdx * ux + pdy * uy

                if is_tip:
                    # Dominancia apical: puntas avanzan suavemente hacia adelante
                    if align < -0.15:
                        continue
                    p_score = pe * (0.85 + 0.70 * align) + 0.42
                else:
                    # Ramificación lateral con ángulo orgánico (~45°-80°)
                    if align > 0.75 or align < -0.35:
                        continue
                    p_score = pe * (0.55 + 0.35 * (1.0 - abs(align - 0.35)))

                if p_score > best_parent_score:
                    best_parent_score = p_score
                    best_py, best_px = py, px
                    best_dx, best_dy = ux, uy
                    best_align = align
                    best_is_tip = is_tip

            if best_py < 0:
                continue

            crowd_pen = 0.18 * max(0, w5 - 2) + (0.35 if (n8 >= 2 and nut_here < 0.25) else 0.0)
            revisit_pen = 0.32 * float(self.visited[y, x]) if nut_here < 0.10 else 0.0
            tip_bonus = 0.48 if best_is_tip else 0.0

            lamp_val = float(phi[y, x])
            odor_val = float(self.odor[y, x])
            tox_val = float(self.toxins[y, x])
            parent_e = float(self.energy[best_py, best_px])

            score = (
                1.45 * lamp_val
                + 1.55 * min(odor_val, 1.5)
                + 1.95 * min(nut_here, 1.5)
                + 0.48 * best_align
                + 0.42 * min(parent_e, 1.4)
                + tip_bonus
                - 2.80 * tox_val
                - crowd_pen
                - revisit_pen
                + float(noise_arr[idx])
            )
            if score > 0.50:
                scored.append((score, y, x, best_py, best_px, best_dx, best_dy))

        if not scored:
            return 0

        scored.sort(key=lambda item: item[0], reverse=True)
        sprouted = 0
        for _, y, x, py, px, ux, uy in scored:
            if sprouted >= growth_budget:
                break
            if self.alive[y, x]:
                continue

            # Re-evaluación dinámica 3x3 y 5x5 para evitar que dos candidatos pegados
            # broten simultáneamente formando un grumo
            live_n = 0
            for dy, dx in NEIGHBORS_8:
                if self.alive[y + dy, x + dx]:
                    live_n += 1
            if live_n == 0:
                continue
            nut_here = float(self.nutrients[y, x])
            if live_n >= 3 and nut_here < 0.25:
                continue
            y0, y1 = max(0, y - 2), min(self.height, y + 3)
            x0, x1 = max(0, x - 2), min(self.width, x + 3)
            local_w5 = int(self.alive[y0:y1, x0:x1].sum())
            if local_w5 > (10 if nut_here >= 0.25 else 4):
                continue
            if self.energy[py, px] < 0.24:
                continue

            transfer = min(0.20, float(self.energy[py, px]) * 0.46)
            self.energy[py, px] -= transfer
            self.alive[y, x] = True
            self.biomass[y, x] = 0.30
            self.energy[y, x] = transfer * 0.90
            self.age[y, x] = 0
            self.visited[y, x] = min(1.0, float(self.visited[y, x]) + 0.70)

            gx = float(phi[y, x + 1] - phi[y, x - 1]) + 1.25 * float(
                self.odor[y, x + 1] - self.odor[y, x - 1]
            )
            gy = float(phi[y + 1, x] - phi[y - 1, x]) + 1.25 * float(
                self.odor[y + 1, x] - self.odor[y - 1, x]
            )
            gn = float(np.hypot(gx, gy))
            if gn > 1e-5:
                gx /= gn
                gy /= gn
            else:
                gx, gy = 0.0, 0.0

            ndx = 0.64 * ux + 0.28 * gx + float(rng.normal(0.0, 0.14))
            ndy = 0.64 * uy + 0.28 * gy + float(rng.normal(0.0, 0.14))
            nn = float(np.hypot(ndx, ndy))
            if nn > 1e-6:
                self.dir_x[y, x] = ndx / nn
                self.dir_y[y, x] = ndy / nn
            else:
                self.dir_x[y, x] = ux
                self.dir_y[y, x] = uy

            sprouted += 1

        self.total_sprouted += sprouted
        return sprouted

    def _is_simple_point(self, y: int, x: int) -> bool:
        """Verifica en O(1) mediante SIMPLE_POINT_LUT si (y, x) puede podarse sin desconectar."""
        mask = 0
        for bit, (dy, dx) in enumerate(NEIGHBORS_8):
            ny, nx = y + dy, x + dx
            if 0 <= ny < self.height and 0 <= nx < self.width and self.alive[ny, nx]:
                mask |= 1 << bit
        return bool(SIMPLE_POINT_LUT[mask])

    def _is_redundant_loop_cell(self, y: int, x: int, max_visit: int = 350) -> bool:
        """
        Verifica mediante BFS acotado si todos los vecinos vivos de (y, x) siguen
        conectados entre sí sin pasar por (y, x). Permite podar bucles vasculares
        redundantes manteniendo 100% garantizada la unicelularidad (1 componente).
        """
        neighbors: List[Tuple[int, int]] = []
        for dy, dx in NEIGHBORS_8:
            ny, nx = y + dy, x + dx
            if 0 <= ny < self.height and 0 <= nx < self.width and self.alive[ny, nx]:
                neighbors.append((ny, nx))
        if len(neighbors) <= 1:
            return len(neighbors) == 1

        targets = set(neighbors[1:])
        visited = {(y, x), neighbors[0]}
        q = deque([neighbors[0]])
        steps = 0
        while q and targets and steps < max_visit:
            cy, cx = q.popleft()
            steps += 1
            for dy, dx in NEIGHBORS_8:
                ny, nx = cy + dy, cx + dx
                if (
                    0 <= ny < self.height
                    and 0 <= nx < self.width
                    and self.alive[ny, nx]
                    and (ny, nx) not in visited
                ):
                    visited.add((ny, nx))
                    if (ny, nx) in targets:
                        targets.remove((ny, nx))
                        if not targets:
                            return True
                    q.append((ny, nx))
        return not targets

    def _prune_starved_cells(self) -> int:
        """
        Retrae puntas improductivas y ramas fuera de la lámpara POVM, reciclando su
        energía y biomasa hacia la célula vecina conectada para financiar ramas útiles.

        Garantiza estrictamente 1 sola componente 8-conexa en todo momento.
        """
        alive_count = int(self.alive.sum())
        if alive_count <= 9:
            return 0

        phi = self.brain.attention_map
        n_alive8 = self._count_alive_neighbors8()

        # Poda de:
        #  (a) células sin energía,
        #  (b) células en contacto con toxinas,
        #  (c) puntas muertas (grado 1) sin alimento ni flujo fuera de la lámpara
        dead_end_useless = (
            (n_alive8 == 1)
            & (self.age > 26)
            & (self.odor < 0.16)
            & (self.flux < 0.08)
            & (phi < 0.34)
        )
        starved_mask = (
            self.alive
            & (self.nutrients < 0.08)
            & (
                (self.energy < 0.12)
                | (self.toxins > 0.22)
                | dead_end_useless
                | ((self.biomass < 0.25) & (phi < 0.22) & (self.age > 35) & (self.flux < 0.09))
            )
        )
        starved_mask[self.core_y, self.core_x] = False

        cand_ys, cand_xs = np.nonzero(starved_mask)
        if len(cand_ys) == 0:
            return 0

        priorities = (
            self.energy[cand_ys, cand_xs]
            + 0.55 * phi[cand_ys, cand_xs]
            + 0.45 * self.biomass[cand_ys, cand_xs]
            + 0.55 * self.flux[cand_ys, cand_xs]
            - 0.95 * self.toxins[cand_ys, cand_xs]
        )
        order = np.argsort(priorities)
        max_prune = max(6, min(24, alive_count // 35))

        pruned = 0
        loop_checks = 0
        for idx in order:
            if pruned >= max_prune or alive_count - pruned <= 9:
                break
            y = int(cand_ys[idx])
            x = int(cand_xs[idx])
            if not self.alive[y, x]:
                continue

            can_remove = self._is_simple_point(y, x)
            if not can_remove and loop_checks < 2 and self.energy[y, x] < 0.07:
                loop_checks += 1
                can_remove = self._is_redundant_loop_cell(y, x)
            if not can_remove:
                continue

            reclaimed = float(self.energy[y, x]) + 0.16 * float(self.biomass[y, x])
            live_neighbors: List[Tuple[int, int]] = []
            for dy, dx in NEIGHBORS_8:
                ny, nx = y + dy, x + dx
                if 0 <= ny < self.height and 0 <= nx < self.width and self.alive[ny, nx]:
                    live_neighbors.append((ny, nx))

            self.alive[y, x] = False
            self.biomass[y, x] = 0.0
            self.energy[y, x] = 0.0
            self.flux[y, x] = 0.0
            self.dir_x[y, x] = 0.0
            self.dir_y[y, x] = 0.0
            self.age[y, x] = 0

            if live_neighbors and reclaimed > 0.0:
                share = reclaimed / len(live_neighbors)
                for ny, nx in live_neighbors:
                    self.energy[ny, nx] = min(2.8, float(self.energy[ny, nx]) + share)

            pruned += 1

        self.total_pruned += pruned
        return pruned

    def step(self) -> Dict[str, float]:
        """Avanza un paso completo de la simulación del micelio unicelular."""
        self.tick += 1

        # 1. Difusión química de nutrientes
        self._diffuse_odor()
        self._diffuse_odor()

        # 2. Liberación de reserva de la espora durante germinación inicial
        if self.spore_reserve > 0.0:
            core_deficit = max(0.0, 2.1 - float(self.energy[self.core_y, self.core_x]))
            release = min(self.spore_reserve, core_deficit, 1.5)
            if release > 0.0:
                self.energy[self.core_y, self.core_x] += release
                self.spore_reserve -= release

        # 3. Absorción de nutrientes y daño por toxinas en cada píxel-célula
        absorbed_before = self.total_absorbed
        feeding = self.alive & (self.nutrients > 0.0)
        if np.any(feeding):
            uptake_cap = 0.048 * (0.45 + 0.55 * self.biomass[feeding])
            absorbed = np.minimum(self.nutrients[feeding], uptake_cap)
            self.nutrients[feeding] -= absorbed
            self.energy[feeding] = np.minimum(
                2.8, self.energy[feeding] + absorbed * 4.8
            )
            self.total_absorbed += float(absorbed.sum())

        toxic_contact = self.alive & (self.toxins > 0.0)
        if np.any(toxic_contact):
            self.energy[toxic_contact] = np.maximum(
                0.0,
                self.energy[toxic_contact] - 0.18 * self.toxins[toxic_contact],
            )

        # 4. Actualización del cerebro cuántico POVM cada `povm_interval` pasos
        if self.tick % self.povm_interval == 0:
            self._update_povm()

        # 5. Transporte citoplasmático activo por la red conectada de células
        self._cytoplasmic_transport(substeps=4)

        # 6. Metabolismo basal + optimización de recursos (penalización fuera de la lámpara)
        phi = self.brain.attention_map
        outside_lamp_penalty = 0.0052 * np.clip(0.38 - phi, 0.0, 0.38)
        maintenance = (0.0016 + outside_lamp_penalty) * (0.35 + 0.65 * self.biomass)
        self.energy[self.alive] = np.maximum(
            0.0, self.energy[self.alive] - maintenance[self.alive]
        )

        # Adaptación de calibre vascular: alto flujo engruesa venas troncales
        target_biomass = np.clip(
            0.18
            + 0.50 * np.tanh(1.7 * self.flux)
            + 0.22 * np.clip(self.energy, 0.0, 1.2)
            + 0.16 * phi,
            0.14,
            1.0,
        )
        self.biomass[self.alive] = (
            0.91 * self.biomass[self.alive] + 0.09 * target_biomass[self.alive]
        )
        self.biomass[self.core_y, self.core_x] = max(
            0.90, float(self.biomass[self.core_y, self.core_x])
        )
        self.age[self.alive] += 1

        # 7. Crecimiento filamentoso de nuevas células conectadas
        sprouted = self._grow_hyphae()

        # 8. Poda conservativa con reciclaje energético (invariante unicelular)
        pruned = self._prune_starved_cells()

        # Retroalimentación con resultados observables del tick (recompensa proxy).
        rec = self.brain.last_record
        if rec is not None and self.selection_mode == "hybrid":
            absorbed_now = float(self.total_absorbed - absorbed_before) if 'absorbed_before' in locals() else 0.0
            action_reward = {
                "nutrientes": np.clip(absorbed_now / 0.18, 0.0, 1.0),
                "explorar": np.clip(sprouted / 12.0, 0.0, 1.0),
                "evitar": np.clip(1.0 - float(self.energy[self.alive & (self.toxins > 0.0)].size) / max(int(self.alive.sum()), 1), 0.0, 1.0),
                "conservar": np.clip(float(self.energy[self.alive].mean()) if np.any(self.alive) else 0.0, 0.0, 1.0),
            }.get(rec.outcome, 0.0)
            self.brain.observe_outcome(float(action_reward))
        stats = {
            "tick": float(self.tick),
            "cells": float(int(self.alive.sum())),
            "total_energy": float(self.energy[self.alive].sum()),
            "mean_energy": (
                float(self.energy[self.alive].mean()) if np.any(self.alive) else 0.0
            ),
            "nutrients_left": float(self.nutrients.sum()),
            "total_absorbed": float(self.total_absorbed),
            "sprouted": float(sprouted),
            "pruned": float(pruned),
            "entropy": rec.von_neumann_entropy if rec else 0.0,
            "surprise": rec.surprise if rec else 0.0,
            "purity": rec.purity if rec else 0.0,
            "coherence": rec.coherence_l1 if rec else 0.0,
            "attention_confidence": rec.confidence if rec else 0.0,
            "prediction_error": rec.prediction_error if rec else 0.0,
            "sensory_anomaly": rec.anomaly if rec else 0.0,
            "selection_temperature": rec.temperature if rec else 0.0,
            "born_selected_probability": rec.born_probs.get(rec.outcome, 0.0) if rec else 0.0,
            "policy_selected_probability": rec.policy_probs.get(rec.outcome, 0.0) if rec and rec.policy_probs else 0.0,
        }
        self.history.append(stats)
        return stats

    def count_connected_components(self) -> int:
        """
        Cuenta el número de componentes 8-conexas del organismo vivo.
        Para un micelio unicelular válido siempre debe ser exactamente 1.
        """
        ys, xs = np.nonzero(self.alive)
        if len(ys) == 0:
            return 0
        visited = np.zeros_like(self.alive)
        comps = 0
        for i in range(len(ys)):
            sy, sx = int(ys[i]), int(xs[i])
            if visited[sy, sx]:
                continue
            comps += 1
            visited[sy, sx] = True
            q = deque([(sy, sx)])
            while q:
                cy, cx = q.popleft()
                for dy, dx in NEIGHBORS_8:
                    ny, nx = cy + dy, cx + dx
                    if (
                        0 <= ny < self.height
                        and 0 <= nx < self.width
                        and self.alive[ny, nx]
                        and not visited[ny, nx]
                    ):
                        visited[ny, nx] = True
                        q.append((ny, nx))
        return comps

    def render_rgb(self, show_lamp: bool = True) -> np.ndarray:
        """
        Genera un frame RGB (H, W, 3) uint8 con estética biológica de microscopía
        de campo oscuro:
          - Sustrato de agar oscuro orgánico.
          - Lámpara cuántica POVM Phi_rho(x, y) como halo azul-esmeralda translúcido.
          - Nutrientes en verde-esmeralda luminoso con halo químico sutil.
          - Toxinas en carmesí de advertencia.
          - Obstáculos en pizarra mineral.
          - Células-píxel del micelio coloreadas por calibre vascular, ATP y flujo:
            puntas finas en marfil-turquesa, venas troncales activas en ámbar-oro.
        """
        h, w = self.height, self.width
        img = np.empty((h, w, 3), dtype=np.float32)

        img[:, :, 0] = 9.0
        img[:, :, 1] = 13.0
        img[:, :, 2] = 15.0

        if show_lamp:
            phi = self.brain.attention_map
            lamp = np.power(np.clip(phi, 0.0, 1.0), 1.45)
            img[:, :, 0] += 8.0 * lamp
            img[:, :, 1] += 46.0 * lamp
            img[:, :, 2] += 60.0 * lamp

        odor_glow = np.clip(self.odor * 0.25, 0.0, 0.42)
        img[:, :, 0] += 9.0 * odor_glow
        img[:, :, 1] += 26.0 * odor_glow
        img[:, :, 2] += 14.0 * odor_glow

        nut = np.clip(self.nutrients / 2.8, 0.0, 1.0)
        nut_mask = nut > 0.02
        if np.any(nut_mask):
            n_v = np.power(nut[nut_mask], 0.72)
            img[nut_mask, 0] = img[nut_mask, 0] * (1.0 - 0.68 * n_v) + 46.0 * n_v
            img[nut_mask, 1] = img[nut_mask, 1] * (1.0 - 0.68 * n_v) + 215.0 * n_v
            img[nut_mask, 2] = img[nut_mask, 2] * (1.0 - 0.68 * n_v) + 122.0 * n_v

        tox = np.clip(self.toxins, 0.0, 1.0)
        tox_mask = tox > 0.03
        if np.any(tox_mask):
            t_v = np.power(tox[tox_mask], 0.78)
            img[tox_mask, 0] = img[tox_mask, 0] * (1.0 - 0.75 * t_v) + 212.0 * t_v
            img[tox_mask, 1] = img[tox_mask, 1] * (1.0 - 0.75 * t_v) + 46.0 * t_v
            img[tox_mask, 2] = img[tox_mask, 2] * (1.0 - 0.75 * t_v) + 54.0 * t_v

        if np.any(self.obstacles):
            img[self.obstacles, 0] = 52.0
            img[self.obstacles, 1] = 58.0
            img[self.obstacles, 2] = 64.0

        if np.any(self.alive):
            a = self.alive
            bio = np.clip(self.biomass[a], 0.0, 1.0)
            ene = np.clip(self.energy[a] / 1.4, 0.0, 1.0)
            flx = np.clip(self.flux[a] * 1.15, 0.0, 1.0)
            fresh = np.clip(1.0 - self.age[a] / 15.0, 0.0, 1.0)

            vitality = np.clip(0.42 + 0.42 * ene + 0.34 * bio + 0.30 * flx, 0.28, 1.22)
            r = (186.0 + 68.0 * np.maximum(bio, flx) + 28.0 * fresh) * vitality
            g = (176.0 + 50.0 * ene + 48.0 * fresh - 20.0 * flx * (1.0 - ene)) * vitality
            b = (130.0 + 102.0 * fresh + 22.0 * ene - 65.0 * bio * (1.0 - fresh)) * vitality

            img[a, 0] = np.clip(r, 0.0, 255.0)
            img[a, 1] = np.clip(g, 0.0, 255.0)
            img[a, 2] = np.clip(b, 0.0, 255.0)

            img[self.core_y, self.core_x] = (255.0, 250.0, 215.0)

        return np.clip(img, 0.0, 255.0).astype(np.uint8)
