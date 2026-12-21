# Micelio Unicelular por Inferencia Activa POVM

Simulación gráfica de un hongo de **Micelio unicelular** donde cada píxel vivo es una célula físicamente unida al resto del organismo (invariante estricto de una sola componente 8-conexa) y todo el micelio optimiza sus recursos finitos decidiendo hacia dónde crecer, reforzar venas y podar ramas improductivas mediante actualización cuántica POVM.

## Ecuación implementada

$$\rho' = \frac{M_m \rho M_m^\dagger}{\mathrm{Tr}(M_m^\dagger M_m \rho)}$$

- **Estado interno ($\rho \in \mathbb{C}^{24 \times 24}$)**: matriz de densidad hermítica, semidefinida positiva y con $\mathrm{Tr}(\rho) = 1$, definida sobre $6 \times 4 = 24$ campos receptivos espaciales de la placa de Petri.
  - Su **diagonal** $\rho_{kk}$ representa el presupuesto de atención y recursos asignado a cada región.
  - Sus **términos fuera de la diagonal** $|\rho_{jk}|$ codifican coherencia cuántica / corredores vasculares acoplados entre múltiples focos de nutrientes.
- **Operadores de medición / "la lámpara" ($\{M_m\}$)**: conjunto POVM completo que satisface exactamente $\sum_m M_m^\dagger M_m = I$:
  - `M_nutrientes`: ilumina focos de alimento detectados por contacto o aroma químico y acopla coherentemente múltiples focos activos.
  - `M_explorar`: ilumina fronteras vírgenes para impulsar el crecimiento exploratorio.
  - `M_evitar`: filtra zonas seguras y deja las regiones tóxicas fuera de la traza.
  - `M_conservar`: protege el núcleo y las venas troncales cuando la energía media baja.
  - `M_sombra`: complemento POVM del subespacio tóxico/estéril ("lo que queda fuera de la lámpara").
- **Proyección espacial por regla de Born**: cada píxel $(x, y)$ recibe la intensidad de atención $\Phi_\rho(x, y) = \langle \phi(x, y) | \rho | \phi(x, y) \rangle$ más el refuerzo de puentes coherentes $|\rho_{jk}|$, guiando el bombeo citoplasmático de ATP y el crecimiento apical de las hifas.

## Arquitectura del organismo unicelular (píxel = célula)

- **Unidad topológica estricta**: cada nueva célula-píxel brota unida a una célula viva existente; al podar ramas hambrientas o fuera de la lámpara, se verifica en $O(1)$ mediante tabla de puntos simples en topología digital (y apertura segura de bucles redundantes) que el organismo **nunca se fragmente** (`componentes conexas = 1`).
- **Reciclaje energético**: las células podadas devuelven su energía y biomasa a sus vecinas conectadas para financiar frentes de crecimiento rentables.
- **Morfología filamentosa real**: inhibición lateral en ventana $5 \times 5$, dominancia apical, ramificación por superávit energético, redes de alimentación densas sobre nutrientes y refuerzo de calibre vascular por flujo citoplasmático.

## Ejecución

Instalar NumPy (si aún no está instalado):

```bash
pip install numpy
```

Lanzar la ventana gráfica interactiva (Tkinter):

```bash
python micelio_gui.py
python micelio_gui.py --scenario red_vascular
python micelio_gui.py --scenario laberinto
```

Controles en la ventana gráfica:
- **Clic izquierdo en la placa**: inyectar **Nutriente**, **Toxina** u **Obstáculo** en vivo.
- **Espacio**: pausar / reanudar.
- **R**: reiniciar escenario.
- **Lámpara $\Phi_\rho$**: activar/desactivar el halo del campo de atención cuántica.

Modo sin pantalla y exportación de imágenes/GIF (requiere `pillow`):

```bash
python micelio_gui.py --headless --steps 480 --save-png micelio_final.png --save-strip micelio_evolucion.png --save-gif micelio.gif
```

## Pruebas automatizadas

```bash
python -m unittest -v tests/test_micelio_povm.py
```

## Archivos de esta rama

- `micelio_povm.py`: cerebro cuántico `POVMQuantumBrain` y motor celular `MyceliumSimulation`.
- `micelio_gui.py`: interfaz gráfica interactiva Tkinter + visor de $|\rho|$ + modo headless.
- `tests/test_micelio_povm.py`: pruebas matemáticas del POVM e invariante unicelular en los 3 escenarios.


## Control híbrido adaptativo (nuevo)

La rama experimental incorpora una política híbrida que combina:
- **POVM/Born** como distribución formal de resultados, registrada sin alterarla.
- **Active Inference aproximada** para ponderar utilidad y ganancia informativa.
- **ACO** para memoria de decisiones mediante feromonas.
- **Physarum** para refuerzo/debilitamiento de conductancias sectoriales.
- **AIS** para detección estadística de anomalías sensoriales.
- **Supervisión adaptativa** para comparar recompensa esperada y observada, calibrar confianza y ajustar exploración.

El modo predeterminado es `selection_mode="hybrid"`. Para un control Born directo, usar `selection_mode="born"` al crear `MyceliumSimulation`.

La política de acción (`policy_probs`) se mantiene separada de las probabilidades Born (`born_probs`). La recompensa actual es un proxy calculado a partir de absorción, crecimiento, contacto con toxinas y energía; por tanto, esta versión demuestra integración de control adaptativo, no metacognición biológica.

Documentación detallada: [docs/ARQUITECTURA_HIBRIDA_MICELIO.md](docs/ARQUITECTURA_HIBRIDA_MICELIO.md).

Pruebas adicionales:

```bash
python -m unittest -v tests/test_micelio_povm.py tests/test_hybrid_algorithms.py
```
