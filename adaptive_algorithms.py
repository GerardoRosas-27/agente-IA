"""Mecanismos híbridos clásicos para atención, optimización y supervisión adaptativa.

No simula colapso físico. Usa POVM como selector probabilístico opcional y combina:
- ACO: memoria de rutas/alternativas mediante feromonas.
- Physarum: refuerzo y debilitamiento de conectividad según flujo.
- Active inference aproximada: utilidad + ganancia informativa - coste.
- AIS: memoria de anomalías y respuestas adaptativas.
- Control metacognitivo: calibración de confianza y temperatura de exploración.

Las señales de recompensa de esta primera versión son proxies observables del simulador;
no deben interpretarse como una demostración de metacognición biológica.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Mapping, Optional

import numpy as np


CHANNELS = ("nutrientes", "explorar", "evitar", "conservar")


def _normalise(values: np.ndarray) -> np.ndarray:
    values = np.maximum(np.asarray(values, dtype=np.float64), 0.0)
    total = float(values.sum())
    if total <= 1e-12:
        return np.full(values.shape, 1.0 / max(values.size, 1), dtype=np.float64)
    return values / total


def _softmax(values: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    t = max(float(temperature), 1e-4)
    z = np.asarray(values, dtype=np.float64) / t
    z -= float(np.max(z))
    exp_z = np.exp(np.clip(z, -60.0, 60.0))
    return _normalise(exp_z)


@dataclass
class HybridDecision:
    """Salida auditable de los mecanismos de decisión."""

    born_probs: Dict[str, float]
    policy_probs: Dict[str, float]
    scores: Dict[str, float]
    expected_rewards: Dict[str, float]
    information_gain: Dict[str, float]
    anomaly: float
    confidence: float
    temperature: float


@dataclass
class MetaMetrics:
    """Estado compacto del controlador metacognitivo."""

    confidence: float = 0.5
    prediction_error_ema: float = 0.0
    anomaly_ema: float = 0.0
    decisions: int = 0
    strategy_changes: int = 0


class PhysarumNetwork:
    """Actualiza conductancias de una red sectorial siguiendo flujo tipo Physarum."""

    def __init__(self, dim: int, decay: float = 0.08, gain: float = 0.35) -> None:
        self.conductance = np.zeros((dim, dim), dtype=np.float64)
        self.decay = float(decay)
        self.gain = float(gain)

    def update(self, adjacency: np.ndarray, activity: np.ndarray) -> np.ndarray:
        adj = np.maximum(np.asarray(adjacency, dtype=np.float64), 0.0)
        adj = 0.5 * (adj + adj.T)
        activity = _normalise(np.asarray(activity, dtype=np.float64))
        # Un nodo activo puede reforzar sus enlaces de salida aunque el destino aún
        # tenga poca actividad: la demanda del enlace usa la media de ambos extremos.
        demand = 0.5 * (activity[:, None] + activity[None, :])
        target = adj * demand
        self.conductance = (1.0 - self.decay) * self.conductance + self.gain * target
        self.conductance = np.maximum(self.conductance, 0.0)
        np.fill_diagonal(self.conductance, 0.0)
        scale = float(self.conductance.max())
        if scale > 1e-12:
            self.conductance /= scale
        return self.conductance.copy()


class AntColonyMemory:
    """Feromonas por canal: refuerza decisiones útiles y evapora las demás."""

    def __init__(self, channels: Iterable[str] = CHANNELS, evaporation: float = 0.06) -> None:
        self.channels = tuple(channels)
        self.pheromone = {name: 1.0 for name in self.channels}
        self.evaporation = float(evaporation)

    def probabilities(self) -> Dict[str, float]:
        vals = np.array([self.pheromone[c] for c in self.channels], dtype=np.float64)
        p = _normalise(vals)
        return {c: float(p[i]) for i, c in enumerate(self.channels)}

    def reinforce(self, channel: str, reward: float) -> None:
        for name in self.channels:
            self.pheromone[name] *= (1.0 - self.evaporation)
        if channel in self.pheromone:
            self.pheromone[channel] += max(0.0, float(reward))
        for name in self.channels:
            self.pheromone[name] = float(np.clip(self.pheromone[name], 0.05, 20.0))


class ImmuneAnomalyMemory:
    """Memoria AIS mínima: estima sorpresa contextual y conserva anomalías recientes."""

    def __init__(self, dim: int, learning_rate: float = 0.08) -> None:
        self.mean = np.zeros(dim, dtype=np.float64)
        self.var = np.ones(dim, dtype=np.float64)
        self.initialized = False
        self.learning_rate = float(learning_rate)
        self.anomaly_ema = 0.0
        self.observations = 0

    def observe(self, features: np.ndarray) -> float:
        x = np.asarray(features, dtype=np.float64).reshape(-1)
        if not self.initialized:
            self.mean = x.copy()
            self.var = np.ones_like(x) * 0.25
            self.initialized = True
            self.observations = 1
            return 0.0
        z = np.abs(x - self.mean) / np.sqrt(np.maximum(self.var, 0.05))
        anomaly = float(np.mean(np.clip(z / 4.0, 0.0, 1.0)))
        lr = self.learning_rate
        delta = x - self.mean
        self.mean += lr * delta
        self.var = (1.0 - lr) * self.var + lr * (delta ** 2)
        self.anomaly_ema = 0.9 * self.anomaly_ema + 0.1 * anomaly
        self.observations += 1
        return anomaly


class HybridCognitiveController:
    """Integra atención probabilística, memoria adaptativa y supervisión."""

    def __init__(
        self,
        dim: int,
        seed: int = 42,
        temperature: float = 0.75,
        learning_rate: float = 0.12,
        use_born_prior: bool = True,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.temperature = float(temperature)
        self.base_temperature = float(temperature)
        self.learning_rate = float(learning_rate)
        self.use_born_prior = bool(use_born_prior)
        self.aco = AntColonyMemory()
        self.physarum = PhysarumNetwork(dim)
        self.immune = ImmuneAnomalyMemory(4 * dim + 1)
        self.metrics = MetaMetrics()
        self.last_decision: Optional[HybridDecision] = None
        self.last_action: Optional[str] = None
        self.last_expected_reward = 0.0
        self.last_context: Optional[np.ndarray] = None

    def decide(
        self,
        born_probs: Mapping[str, float],
        nutrients: np.ndarray,
        toxins: np.ndarray,
        frontier: np.ndarray,
        veins: np.ndarray,
        energy_ratio: float,
        sector_connectivity: np.ndarray,
    ) -> HybridDecision:
        """Calcula la política híbrida sin alterar la distribución Born original."""
        vectors = {
            "nutrientes": _normalise(nutrients),
            "explorar": _normalise(frontier),
            "evitar": _normalise(toxins),
            "conservar": _normalise(veins),
        }
        nut = np.asarray(nutrients, dtype=np.float64)
        tox = np.asarray(toxins, dtype=np.float64)
        front = np.asarray(frontier, dtype=np.float64)
        vein = np.asarray(veins, dtype=np.float64)
        features = np.concatenate([
            _normalise(nut), _normalise(tox), _normalise(front), _normalise(vein),
            np.array([np.clip(energy_ratio, 0.0, 3.0) / 3.0]),
        ])
        # La memoria inmune compara cambios sensoriales contra su distribución histórica.
        anomaly = self.immune.observe(features)
        novelty = np.clip(np.abs(features - self.immune.mean), 0.0, 1.0)
        information = {
            "nutrientes": float(np.mean(novelty[: len(nut)])),
            "explorar": float(np.mean(novelty[len(nut) + len(tox):len(nut) + len(tox) + len(front)])),
            "evitar": float(np.mean(novelty[len(nut):len(nut) + len(tox)])),
            "conservar": float(np.mean(novelty[len(nut) + len(tox) + len(front):-1])),
        }
        activity = 0.35 * vectors["nutrientes"] + 0.30 * vectors["explorar"] + 0.20 * vectors["evitar"] + 0.15 * vectors["conservar"]
        conductance = self.physarum.update(sector_connectivity, activity)
        # El soporte de Physarum se calcula por canal: favorece alternativas conectadas
        # con el patrón de actividad actual, no añade un sesgo constante a todas.
        network_support = {
            channel: float(vectors[channel] @ conductance @ activity)
            for channel in CHANNELS
        }

        max_nut = float(np.max(nut)) if nut.size else 0.0
        max_tox = float(np.max(tox)) if tox.size else 0.0
        max_front = float(np.max(front)) if front.size else 0.0
        max_vein = float(np.max(vein)) if vein.size else 0.0
        scarcity = float(np.clip(1.0 - energy_ratio, 0.0, 1.0))
        expected = {
            "nutrientes": float(np.tanh(max_nut)),
            "explorar": float(np.tanh(max_front)) * (0.45 + 0.55 * (1.0 - min(max_nut, 1.0))),
            "evitar": float(np.tanh(max_tox)),
            "conservar": scarcity * float(np.tanh(max_vein + 0.1)),
        }
        aco_probs = self.aco.probabilities()
        born = {c: max(0.0, float(born_probs.get(c, 0.0))) for c in CHANNELS}
        born_vec = _normalise(np.array([born[c] for c in CHANNELS]))
        scores = {}
        for i, channel in enumerate(CHANNELS):
            utility = expected[channel]
            epistemic = information[channel]
            pheromone = np.log(max(aco_probs[channel], 1e-8))
            prior = np.log(max(born_vec[i], 1e-8)) if self.use_born_prior else 0.0
            risk_penalty = max_tox if channel in ("nutrientes", "explorar") else 0.0
            scores[channel] = (
                1.35 * utility + 0.85 * epistemic + 0.20 * pheromone
                + 0.18 * prior + 0.12 * network_support[channel]
                - 0.75 * risk_penalty
            )
        probs_arr = _softmax(np.array([scores[c] for c in CHANNELS]), self.temperature)
        policy = {c: float(probs_arr[i]) for i, c in enumerate(CHANNELS)}
        confidence = float(np.clip(1.0 - self.metrics.prediction_error_ema, 0.05, 0.99))
        decision = HybridDecision(
            born_probs={str(name): float(value) for name, value in born_probs.items()},
            policy_probs=policy,
            scores=scores,
            expected_rewards=expected,
            information_gain=information,
            anomaly=anomaly,
            confidence=confidence,
            temperature=self.temperature,
        )
        self.last_decision = decision
        self.last_context = features
        return decision

    def select(self, decision: HybridDecision, deterministic: bool = False) -> str:
        probs = np.array([decision.policy_probs[c] for c in CHANNELS], dtype=np.float64)
        if deterministic:
            action = CHANNELS[int(np.argmax(probs))]
        else:
            action = CHANNELS[int(self.rng.choice(len(CHANNELS), p=_normalise(probs)))]
        self.last_action = action
        self.last_expected_reward = float(decision.expected_rewards[action])
        self.metrics.decisions += 1
        return action

    def feedback(self, observed_reward: float, action: Optional[str] = None) -> float:
        """Evalúa un resultado observado (0..1) y adapta memoria, confianza y exploración."""
        chosen = action or self.last_action
        if chosen is None:
            return 0.0
        observed = float(np.clip(observed_reward, 0.0, 1.0))
        error = abs(self.last_expected_reward - observed)
        lr = self.learning_rate
        self.metrics.prediction_error_ema = (
            (1.0 - lr) * self.metrics.prediction_error_ema + lr * error
        )
        self.metrics.confidence = float(np.clip(1.0 - self.metrics.prediction_error_ema, 0.05, 0.99))
        self.aco.reinforce(chosen, observed)
        old_temp = self.temperature
        # Si las predicciones fallan, explora más; si acierta de forma sostenida, explora menos.
        target = self.base_temperature * (1.0 + 1.8 * self.metrics.prediction_error_ema)
        self.temperature = float(np.clip(0.85 * self.temperature + 0.15 * target, 0.15, 2.5))
        if abs(self.temperature - old_temp) > 0.015:
            self.metrics.strategy_changes += 1
        return error

    def state_dict(self) -> Dict[str, object]:
        return {
            "temperature": self.temperature,
            "metrics": {
                "confidence": self.metrics.confidence,
                "prediction_error_ema": self.metrics.prediction_error_ema,
                "anomaly_ema": self.immune.anomaly_ema,
                "decisions": self.metrics.decisions,
                "strategy_changes": self.metrics.strategy_changes,
            },
            "pheromone": dict(self.aco.pheromone),
        }
