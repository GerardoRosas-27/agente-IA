# Arquitectura híbrida de atención y supervisión para Micelio

## Objetivo de investigación

Comprobar si la combinación de algoritmos conocidos de autoorganización y decisión mejora la atención distribuida, la optimización energética y la capacidad de supervisar el desempeño del propio sistema. La implementación es una simulación clásica inspirada en mecanismos de organismos; no representa procesamiento cuántico físico ni demuestra metacognición biológica.

## Mecanismos implementados

| Mecanismo | Implementación | Papel |
|---|---|---|
| POVM / regla de Born | `POVMQuantumBrain` | Distribución formal de resultados de medición y actualización de `rho`. |
| Active Inference aproximada | `HybridCognitiveController.decide` | Pondera utilidad esperada, novedad informativa, coste/riesgo y estado energético. |
| Ant Colony Optimization | `AntColonyMemory` | Feromonas por canal; evaporación y refuerzo de decisiones con recompensa. |
| Physarum | `PhysarumNetwork` | Conductancia sectorial reforzada por actividad y debilitada por decaimiento. |
| Artificial Immune System | `ImmuneAnomalyMemory` | Detecta desviaciones sensoriales y mantiene estadísticas adaptativas. |
| Supervisión metacognitiva | `HybridCognitiveController.feedback` | Compara recompensa esperada con observada, actualiza confianza y temperatura de exploración. |

## Flujo de decisión

1. El micelio produce señales sectoriales de nutrientes, toxinas, frontera y venas.
2. El cerebro construye el POVM completo y calcula las probabilidades de Born originales.
3. El controlador actualiza conductancias tipo Physarum y memoria de anomalías.
4. Calcula puntuaciones por canal:
   
   `score = 1.35 utilidad + 0.85 información + 0.20 log(feromona) + 0.18 log(Born) + soporte_red - penalización_riesgo`

5. Aplica softmax con temperatura adaptativa y elige entre nutrientes, explorar, evitar y conservar.
6. Se actualiza `rho` con el operador POVM seleccionado y evoluciona el campo de atención.
7. Tras el crecimiento, absorción y poda, el simulador entrega una recompensa proxy de 0 a 1 para el canal elegido.
8. El controlador estima el error de predicción, actualiza confianza, feromonas y temperatura.

## Separación epistemológica importante

- `born_probs` es la distribución de resultados derivada de los efectos POVM. No debe confundirse con la política de acción.
- `policy_probs` es una distribución clásica híbrida que combina heurísticas y memorias adaptativas.
- La actualización de densidad se conserva como formalismo matemático. No implica que el micelio real use colapso cuántico.
- La red Physarum actualiza una matriz de conductancia sectorial a partir de la conectividad agregada que entrega el simulador; no es todavía un grafo anatómico completo de hifas.
- La anomalía AIS es una desviación estadística de señales, no una detección semántica de errores.
- La recompensa usada en esta versión es un proxy observable del tick. Para una afirmación fuerte de metacognición se requiere medir resultados causales de cada acción, predicción explícita de transiciones y pruebas de transferencia.

## Modos de comparación

El constructor de `POVMQuantumBrain` y `MyceliumSimulation` acepta:

- `selection_mode="hybrid"` (predeterminado): política híbrida ACO + Physarum + Active Inference aproximada + AIS + feedback.
- `selection_mode="born"`: selección directa según Born entre los cuatro canales de acción. La masa del canal `sombra` permanece registrada, pero no es una acción.

Usar las mismas semillas, escenarios, duración y condiciones iniciales para comparar ambos modos. El CLI permite ejecutar ambos: `python micelio_gui.py --headless --selection-mode hybrid` y `python micelio_gui.py --headless --selection-mode born`.

## Telemetría

Cada tick de simulación incluye:
- `attention_confidence`
- `prediction_error`
- `sensory_anomaly`
- `selection_temperature`
- `born_selected_probability`
- `policy_selected_probability`

El registro POVM también expone `born_probs`, `policy_probs`, `decision_scores`, `confidence`, `anomaly` y `temperature`.

## Pruebas

```bash
python -m unittest -v tests/test_micelio_povm.py tests/test_hybrid_algorithms.py
```

## Próximos experimentos necesarios

1. Ejecutar al menos 20 semillas por escenario y reportar media, desviación e intervalos de confianza.
2. Comparar hybrid vs born vs softmax clásico con presupuestos y sensores idénticos.
3. Ablacionar ACO, Physarum, AIS, información epistémica y feedback por separado.
4. Introducir cambios ambientales no anunciados y medir detección, tiempo de adaptación y coste de recuperación.
5. Registrar predicciones antes de cada acción y resultados posteriores; calcular calibración de confianza (Brier score / ECE).
6. Verificar que la temperatura cambia por error predictivo y que esa adaptación mejora resultados fuera de muestra, no solo la recompensa proxy de entrenamiento.
7. Sustituir la conectividad sectorial aproximada por agregación de enlaces reales entre células/hifas y probar sectores cercanos pero desconectados.

## Criterio mínimo para hablar de metacognición funcional

No basta con tener una variable llamada confianza ni con cambiar la temperatura. El sistema debe:
- predecir resultados antes de actuar;
- estimar la incertidumbre de esas predicciones;
- detectar su propio deterioro o error;
- modificar la estrategia como consecuencia;
- mejorar de forma reproducible frente a controles sin supervisión;
- generalizar a escenarios que no participaron en el ajuste.

Hasta que se cumplan esos criterios, describir el resultado como **control adaptativo con supervisión de desempeño**, no como metacognición demostrada.
