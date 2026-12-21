"""Pruebas de los mecanismos híbridos de atención y supervisión."""
from __future__ import annotations

import unittest

import numpy as np

from adaptive_algorithms import (
    AntColonyMemory,
    HybridCognitiveController,
    ImmuneAnomalyMemory,
    PhysarumNetwork,
)
from micelio_povm import MyceliumSimulation, POVMQuantumBrain


class TestHybridAlgorithms(unittest.TestCase):
    def test_physarum_reinforces_active_edges(self) -> None:
        network = PhysarumNetwork(4)
        adjacency = np.ones((4, 4), dtype=float)
        np.fill_diagonal(adjacency, 0.0)
        activity = np.array([1.0, 0.0, 0.0, 0.0])
        result = network.update(adjacency, activity)
        self.assertTrue(np.allclose(result, result.T))
        self.assertTrue(np.all(np.diag(result) == 0.0))
        self.assertGreater(float(result[0, 1]), float(result[2, 3]))

    def test_aco_evaporation_and_reinforcement(self) -> None:
        memory = AntColonyMemory(evaporation=0.1)
        memory.reinforce("nutrientes", 1.0)
        probs = memory.probabilities()
        self.assertGreater(probs["nutrientes"], probs["explorar"])
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=12)

    def test_immune_memory_detects_distribution_shift(self) -> None:
        memory = ImmuneAnomalyMemory(3)
        self.assertEqual(memory.observe(np.zeros(3)), 0.0)
        anomaly = memory.observe(np.ones(3) * 4.0)
        self.assertGreater(anomaly, 0.5)
        self.assertGreater(memory.observations, 1)

    def test_hybrid_policy_is_separate_from_born_distribution(self) -> None:
        dim = 24
        controller = HybridCognitiveController(dim, seed=9)
        born = {"nutrientes": 0.25, "explorar": 0.25, "evitar": 0.25, "conservar": 0.25, "sombra": 0.0}
        nutrients = np.zeros(dim); nutrients[2] = 2.0
        toxins = np.zeros(dim); toxins[18] = 0.8
        frontier = np.linspace(0.1, 1.0, dim)
        veins = np.ones(dim) * 0.3
        adjacency = np.ones((dim, dim)) - np.eye(dim)
        decision = controller.decide(born, nutrients, toxins, frontier, veins, 0.8, adjacency)
        self.assertAlmostEqual(sum(decision.born_probs.values()), 1.0, places=12)
        self.assertAlmostEqual(sum(decision.policy_probs.values()), 1.0, places=12)
        self.assertEqual(born["sombra"], 0.0)
        self.assertTrue(all(np.isfinite(list(decision.scores.values()))))
        selected = controller.select(decision, deterministic=True)
        self.assertIn(selected, ("nutrientes", "explorar", "evitar", "conservar"))
        old_temperature = controller.temperature
        controller.feedback(0.0)
        self.assertGreaterEqual(controller.metrics.decisions, 1)
        self.assertTrue(0.15 <= controller.temperature <= 2.5)
        self.assertGreaterEqual(controller.metrics.prediction_error_ema, 0.0)

    def test_povm_brain_records_born_and_hybrid_policy(self) -> None:
        brain = POVMQuantumBrain(80, 60, seed=5, selection_mode="hybrid")
        dim = brain.dim
        record = brain.step(
            np.linspace(0.0, 1.0, dim),
            np.zeros(dim),
            np.linspace(1.0, 0.0, dim),
            np.ones(dim) * 0.2,
            np.ones((dim, dim)) - np.eye(dim),
            energy_ratio=0.8,
        )
        self.assertLess(record.completeness_error, 1e-9)
        self.assertAlmostEqual(sum(record.born_probs.values()), 1.0, places=9)
        self.assertIsNotNone(record.policy_probs)
        self.assertAlmostEqual(sum(record.policy_probs.values()), 1.0, places=9)
        self.assertIn(record.outcome, record.policy_probs)

    def test_simulation_exposes_metacognitive_metrics(self) -> None:
        sim = MyceliumSimulation(width=80, height=60, scenario="forrajeo", seed=3)
        stats = sim.step()
        for key in ("attention_confidence", "prediction_error", "sensory_anomaly", "selection_temperature", "policy_selected_probability", "born_selected_probability"):
            self.assertIn(key, stats)
            self.assertTrue(np.isfinite(stats[key]))
        self.assertEqual(sim.count_connected_components(), 1)


if __name__ == "__main__":
    unittest.main()
