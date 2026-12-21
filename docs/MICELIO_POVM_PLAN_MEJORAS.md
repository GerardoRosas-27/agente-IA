# Plan de correcciones y mejoras — Micelio POVM

> Documento de handoff para un segundo agente de desarrollo.
>
> Rama de referencia: `simulacion-micelio-povm`
> Commit auditado: `7f33685e6a2244f629e8620dd04f06f2a1e7201a`
> Rama de documentación: `docs/micelio-povm-plan`
>
> **Alcance:** este documento registra hallazgos de revisión y define trabajo verificable. No afirma que las correcciones estén implementadas ni que las pruebas hayan sido ejecutadas durante esta revisión.

## 1. Objetivo

Evolucionar la simulación de micelio hacia un organismo artificial adaptativo cuya toma de decisiones pueda evaluarse experimentalmente. Mantener separadas y medibles estas capas:

1. Formalismo matemático POVM y actualización de estado.
2. Política de selección de acciones.
3. Cuerpo/estructura celular y conectividad física.
4. Economía energética.
5. Aprendizaje, memoria y predicción.

No describir el sistema como cuántico físico, cognitivo o metacognitivo demostrado. Actualmente es una simulación clásica que utiliza un formalismo matemático de matrices de densidad y operadores POVM.

## 2. Contexto técnico revisado

Archivos principales identificados:

- `micelio_povm.py`: cerebro POVM, estado interno y motor celular.
- `micelio_gui.py`: interfaz Tkinter, telemetría, visualización de `|rho|` y ejecución headless.
- `tests/test_micelio_povm.py`: pruebas de propiedades matemáticas y conectividad.
- `README_MICELIO.md`: descripción del experimento y comandos de ejecución.

El modelo usa un estado `rho` de dimensión 24, cinco canales (nutrientes, explorar, evitar, conservar y sombra), crecimiento/poda celular y una estructura espacial dividida en sectores receptivos.

## 3. Hallazgos y correcciones prioritarias

### P0 — Separar probabilidad Born de política de acción

**Hallazgo:** en `step()` se calculan probabilidades POVM y después se transforman con una potencia (exponente 1.30) y renormalización antes de muestrear. Además, el canal `sombra` queda fuera de los canales activos seleccionables.

**Riesgo:** la distribución final no es la distribución POVM original. La interfaz puede mostrar probabilidades de Born mientras la acción se elige con otra distribución, lo que dificulta interpretar resultados.

**Trabajo requerido:**

- Conservar y exponer `p_born[m] = Tr(M_m† M_m rho)` sin modificar.
- Implementar una política separada `pi(action | observation, state)`.
- Documentar explícitamente si se muestrea de Born, de una distribución condicionada o de una política transformada.
- Si se excluye `sombra`, calcular y reportar la masa excluida y normalizar explícitamente la distribución condicionada de los otros canales.
- Evitar que el nombre o la telemetría de una variable sugiera que la distribución transformada es Born.
- Hacer configurable la temperatura/exponente de la política, con valor neutro que no altere Born.
- Añadir pruebas que comprueben que las probabilidades Born suman uno, que la política suma uno y que ambas no se confunden.

**Criterio de aceptación:** telemetría y pruebas muestran por separado probabilidades POVM, masa condicionada y probabilidades finales de acción. Debe poder ejecutarse una política de muestreo Born sin transformación adicional.

### P0 — Hacer que la conectividad sectorial derive del cuerpo real

**Hallazgo:** en `_sense_for_povm()`, `sector_conn` se calcula a partir de `brain.sector_adj` y de la masa normalizada por sector. Es una aproximación geométrica/ponderada, no necesariamente el grafo real de conexiones celulares.

**Riesgo:** el acoplamiento usado en la dinámica interna puede representar proximidad entre sectores en vez de conectividad física del micelio.

**Trabajo requerido:**

- Construir un grafo celular explícito desde las células vivas y sus vecindades/conexiones.
- Agregar ese grafo a nivel sector: número de enlaces intersectoriales, flujo y/o conductancia efectiva.
- Mantener separadas proximidad geométrica y conectividad anatómica.
- Definir cómo se agregan conexiones intrasegmento e intersegmento y cómo se normaliza la matriz.
- Actualizarla después de crecimiento, anastomosis y poda, o usar una actualización incremental validada.
- Utilizar la conectividad física agregada para el acoplamiento que pretenda representar rutas vasculares.
- Añadir pruebas donde dos sectores próximos pero desconectados no aparezcan como conectados físicamente, y donde una conexión real sí se refleje.

**Criterio de aceptación:** la matriz física coincide con un cálculo de referencia sobre el grafo celular para escenarios pequeños y después de operaciones de crecimiento/poda.

### P0 — Balance energético auditable

**Hallazgo:** el motor incluye absorción, mantenimiento, transporte, reciclaje y reserva, pero hace falta una contabilidad global explícita que permita rastrear el origen y destino de toda la energía. El reciclaje puede usar coeficientes y saturaciones; la reserva inicial debe registrarse como fuente.

**Trabajo requerido:**

- Definir unidades y significado de cada término energético.
- Mantener contadores acumulados de energía inicial, absorbida, consumida por mantenimiento, disipada, transferida, reciclada y energía actual.
- Evitar contabilizar transferencias internas como creación o pérdida global.
- Registrar el rendimiento de reciclaje y la fracción disipada.
- Añadir un balance por tick y otro acumulado.
- Establecer tolerancia numérica y detectar valores negativos, NaN o energía creada/destruida fuera de tolerancia.
- Documentar explícitamente cualquier fuente externa o término de energía no conservativo.

Identidad contable sugerida (adaptar a las variables y convenciones reales):

```text
E_inicial + E_absorbida + E_entradas_externas
= E_actual + E_disipada + E_salidas_externas
  + E_almacenada_fuera_del_estado
```

Las transferencias entre células no deben aparecer en el balance neto global porque se cancelan.

**Criterio de aceptación:** pruebas deterministas de varios ticks verifican el balance dentro de una tolerancia declarada, incluyendo poda, reciclaje y absorción.

### P1 — Distinguir coherencia matemática de conectividad y función

**Hallazgo:** los términos fuera de la diagonal de `rho` se interpretan como coherencia entre sectores. El campo visual incorpora refuerzos/puentes derivados de magnitudes de coherencia.

**Riesgo:** una magnitud no diagonal no demuestra por sí sola una conexión física, coordinación funcional, información mutua útil ni capacidad predictiva.

**Trabajo requerido:**

- Exponer por separado: coherencia l1, conectividad física, flujo real y coordinación funcional.
- No presentar `abs(rho[j,k])` como enlace anatómico.
- Documentar qué operación concreta convierte coherencia en sesgo de crecimiento o visualización.
- Comprobar si los puentes visuales son solo overlays o si también modifican la dinámica.
- Si afectan la dinámica, añadir ablación que los desactive.
- Añadir una prueba de positividad, hermiticidad y traza después de cada actualización y para casos límite.

**Criterio de aceptación:** la interfaz y los logs distinguen inequívocamente las cuatro magnitudes y no infieren conectividad física a partir de coherencia.

### P1 — Validación topológica de crecimiento y poda

**Hallazgo:** el diseño declara un invariante de una sola componente 8-conexa y usa una tabla de puntos simples/BFS para controlar la poda.

**Trabajo requerido:**

- Verificar el invariante global tras cada operación de crecimiento, poda y anastomosis en modo de depuración/pruebas.
- Comparar la decisión local de la LUT con un BFS global de referencia en configuraciones pequeñas.
- Probar bordes, esquinas, vecindades diagonales, bucles, cuellos de un píxel y patrones límite.
- Verificar que nunca se elimina la última célula ni se destruye el núcleo.
- Comprobar que el criterio local de topología se corresponde con la conectividad 8-conexa global que declara el modelo.
- Medir coste de la verificación para evitar introducir un cuello de botella en simulaciones largas.

**Criterio de aceptación:** pruebas exhaustivas de los 256 patrones locales y pruebas globales de escenarios pequeños no detectan fragmentación; los invariantes se verifican también en ejecuciones prolongadas con múltiples semillas.

### P1 — Política experimental y reproducibilidad

**Trabajo requerido:**

- Hacer que todos los escenarios y experimentos acepten una semilla explícita.
- Registrar configuración, semilla, versión/commit, parámetros, escenario y métricas.
- Ejecutar lotes de semillas y reportar media, desviación, intervalos de confianza y distribución de resultados.
- Separar resultados de una ejecución ilustrativa de resultados agregados.
- Guardar series temporales de energía, células, componentes, absorción, poda, sorpresa, entropía y coherencia.
- Añadir exportación CSV/JSON reproducible.
- Evitar comparar métodos con escenarios, semillas o presupuestos computacionales distintos.

**Criterio de aceptación:** una ejecución puede reproducirse con el mismo comando/configuración y produce métricas equivalentes dentro de tolerancias definidas.

## 4. Programa de experimentos de ablación

La hipótesis central no debe ser «POVM es mejor» sino «¿qué componente aporta qué mejora medible?».

Ejecutar al menos estos brazos:

| Brazo | Configuración | Pregunta |
|---|---|---|
| A | Sistema completo | Rendimiento de referencia |
| B | Sin coherencia fuera de diagonal | ¿Aporta algo la coherencia? |
| C | Sin acoplamiento de coherencia al crecimiento | ¿El efecto es solo visual o funcional? |
| D | Conectividad geométrica, sin grafo físico | ¿Aporta valor la anatomía explícita? |
| E | Política heurística clásica | ¿POVM supera una línea base simple? |
| F | Muestreo Born directo | ¿Qué cambia al retirar la transformación de política? |
| G | Sin memoria (cuando se implemente) | ¿La memoria mejora adaptación? |

Métricas mínimas:

- Energía neta y eficiencia: alimento absorbido por unidad de energía gastada.
- Supervivencia y tiempo hasta colapso.
- Cobertura espacial y tiempo hasta encontrar nutrientes.
- Longitud/eficiencia de rutas y redundancia.
- Fragmentaciones (objetivo: cero si el invariante es estricto).
- Respuesta a toxinas y coste de evitación.
- Rendimiento ante cambios del entorno.
- Variabilidad entre semillas.

Usar entornos comparables: forrajeo, red vascular, laberinto, distribución aleatoria de nutrientes, toxinas, y cambios de ubicación durante la simulación.

**Control esencial:** las líneas base deben disponer del mismo presupuesto energético, sensores, acciones permitidas, condiciones iniciales y número de pasos.

## 5. Extensión futura: memoria, predicción y metacognición

No mezclar esta fase con las correcciones matemáticas P0. Primero estabilizar y medir el sistema base.

### Fase M1 — Memoria estructural

Mantener un registro por región de visitas, alimento obtenido, coste energético, toxinas y resultado de acciones. Definir decaimiento/retención y separar observaciones de inferencias.

### Fase M2 — Predicción de transiciones

Aprender un modelo `P(siguiente_estado | estado, acción)` o una aproximación equivalente. Antes de actuar, estimar el resultado esperado y su coste. Evaluar predicciones fuera de muestra mediante error de calibración, Brier score/log-loss y comparación con una política reactiva.

### Fase M3 — Supervisión de incertidumbre

Estimar incertidumbre predictiva y detectar sorpresa/model mismatch. La sorpresa `-ln p` de un resultado POVM no equivale automáticamente a incertidumbre metacognitiva; definir métricas separadas:

- incertidumbre del modelo;
- incertidumbre de la política;
- error de predicción observado;
- sorpresa de observación.

### Fase M4 — Adaptación de estrategia

Permitir que el organismo ajuste parámetros de exploración, conservación y crecimiento a partir del rendimiento pasado. Restringir cambios para que sean trazables y reversibles. Evaluar transferencia a escenarios no vistos.

**Criterio de metacognición operacional:** el sistema identifica de forma medible cuándo sus predicciones son poco fiables y cambia su estrategia en consecuencia, mejorando resultados frente a un control sin esa señal. No basta con mostrar una variable llamada «confianza» o «sorpresa».

## 6. Plan de ejecución recomendado

1. **P0.1:** auditar y separar Born/política; pruebas unitarias.
2. **P0.2:** construir conectividad física desde el grafo celular; pruebas de referencia.
3. **P0.3:** balance energético; pruebas contables por tick.
4. **P1.1:** separar métricas de coherencia, anatomía y flujo.
5. **P1.2:** fortalecer pruebas topológicas y stress tests.
6. **P1.3:** añadir semillas, logs y exportación de resultados.
7. **E1:** ejecutar ablaciones y líneas base con presupuesto igualado.
8. **M1–M4:** solo después, incorporar memoria, predicción y supervisión metacognitiva.

Cada etapa debe ser un cambio pequeño y revisable. No reescribir el motor completo en una sola entrega.

## 7. Instrucciones para el segundo agente

Antes de modificar código:

1. Leer este documento y revisar el estado actual de la rama de referencia.
2. Confirmar que los nombres de funciones y fragmentos citados siguen vigentes; si cambiaron, localizar el equivalente.
3. Ejecutar la suite existente y registrar el resultado real.
4. Crear una rama de trabajo desde `simulacion-micelio-povm` (no desde esta rama documental salvo que se acuerde).
5. No modificar silenciosamente la semántica del POVM ni llamar «Born» a una distribución transformada.
6. Mantener compatibilidad con el modo headless y la interfaz, o documentar cambios.
7. Añadir pruebas antes o junto con cada corrección.
8. Entregar un resumen con archivos modificados, comandos ejecutados, resultados, limitaciones y commit.

No asumir que una recomendación de este documento es un bug confirmado sin verificar el código actual. En particular, validar los efectos de `sombra`, los puentes de coherencia y el balance energético siguiendo el flujo completo de datos.

## 8. Definición de terminado

Una entrega se considera lista cuando:

- La suite existente y las nuevas pruebas pasan.
- Las propiedades POVM se verifican numéricamente en casos normales y límite.
- Born y política aparecen separadas en código, telemetría y documentación.
- La conectividad física se deriva del grafo celular y se contrasta con una referencia.
- El balance energético está cerrado y auditado.
- El invariante topológico se somete a pruebas de estrés.
- Los experimentos son reproducibles y las comparaciones usan controles justos.
- README y métricas no hacen afirmaciones más fuertes que la evidencia.

## 9. Comandos de referencia

Desde la raíz del proyecto:

```bash
python -m unittest -v tests/test_micelio_povm.py
python micelio_gui.py --headless --steps 480 --save-png micelio_final.png --save-strip micelio_evolucion.png
```

El segundo comando requiere las dependencias de renderizado indicadas por el proyecto. Registrar cualquier dependencia adicional que sea necesaria.

---

**Estado del documento:** plan de trabajo / handoff.  
**Estado de implementación:** pendiente de ejecución por el agente asignado.
