"""
Interfaz gráfica interactiva para la simulación del hongo de Micelio unicelular
gobernado por operadores POVM:

    rho' = (M_m @ rho @ M_m^dagger) / Tr(M_m^dagger @ M_m @ rho)

Uso interactivo (ventana gráfica Tkinter):
    python micelio_gui.py
    python micelio_gui.py --scenario red_vascular
    python micelio_gui.py --scenario laberinto --scale 5

Modo sin pantalla / exportación visual:
    python micelio_gui.py --headless --steps 450 --save-png micelio_final.png --save-strip micelio_evolucion.png
"""
from __future__ import annotations

import argparse
from typing import Dict, List, Optional

import numpy as np

from micelio_povm import MyceliumSimulation, POVM_CHANNELS


def _rgb_to_ppm_bytes(rgb: np.ndarray) -> bytes:
    """Convierte un arreglo uint8 (H, W, 3) en bytes PPM P6 nativos para tk.PhotoImage."""
    h, w, _ = rgb.shape
    header = f"P6\n{w} {h}\n255\n".encode("ascii")
    return header + np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()


def render_rho_heatmap_rgb(rho: np.ndarray, cell_px: int = 7) -> np.ndarray:
    """
    Renderiza la magnitud |rho_jk| de la matriz de densidad (K x K) como mapa de calor:
      - Diagonal |rho_kk| en ámbar-oro (masa de atención por sector espacial).
      - Fuera de la diagonal |rho_jk| en turquesa-cian (coherencia cuántica entre sectores).
    """
    mag = np.abs(rho).astype(np.float32)
    dim = mag.shape[0]
    diag_max = max(float(np.max(np.diag(mag))), 1e-6)
    off = mag.copy()
    np.fill_diagonal(off, 0.0)
    off_max = max(float(np.max(off)), 1e-6)

    grid = np.zeros((dim, dim, 3), dtype=np.uint8)
    for j in range(dim):
        for k in range(dim):
            if j == k:
                v = min(1.0, float(mag[j, k]) / diag_max) ** 0.65
                grid[j, k] = (
                    int(18 + 235 * v),
                    int(24 + 185 * v),
                    int(28 + 60 * v),
                )
            else:
                v = min(1.0, float(mag[j, k]) / off_max) ** 0.72
                grid[j, k] = (
                    int(12 + 30 * v),
                    int(18 + 190 * v),
                    int(22 + 210 * v),
                )

    return np.repeat(np.repeat(grid, cell_px, axis=0), cell_px, axis=1)


class MyceliumGUIApp:
    """Ventana gráfica Tkinter en tiempo real para el simulador de micelio POVM."""

    BG = "#0c1114"
    CARD = "#131b20"
    BORDER = "#223038"
    FG = "#e6eef2"
    MUTED = "#8fa3ad"
    ACCENT = "#4fd1b5"
    GOLD = "#f0c36d"
    CRIMSON = "#df5a62"

    CHANNEL_COLORS: Dict[str, str] = {
        "nutrientes": "#3dd68c",
        "explorar": "#4fc3dc",
        "evitar": "#e05b63",
        "conservar": "#f0c36d",
        "sombra": "#6d7d87",
    }

    def __init__(
        self,
        sim: MyceliumSimulation,
        scale: int = 4,
        auto_close_after: int = 0,
        snapshot_path: str = "",
    ) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.sim = sim
        self.scale = max(2, scale)
        self.auto_close_after = auto_close_after
        self.snapshot_path = snapshot_path

        self.running = True
        self.steps_per_frame = 2
        self.show_lamp_var = None
        self.tool_var = None
        self.scenario_var = None
        self.speed_var = None
        self._frames_rendered = 0
        self._photo_main = None
        self._photo_rho = None
        self._canvas_img_id = None
        self._rho_img_id = None

        self.root = tk.Tk()
        self.root.title("Micelio Unicelular — Inferencia Activa POVM")
        self.root.configure(bg=self.BG)
        self.root.resizable(False, False)

        self.show_lamp_var = tk.BooleanVar(value=True)
        self.tool_var = tk.StringVar(value="nutriente")
        self.scenario_var = tk.StringVar(value=sim.scenario)
        self.speed_var = tk.IntVar(value=2)

        self._build_ui()
        self.root.bind("<space>", lambda _e: self.toggle_running())
        self.root.bind("<r>", lambda _e: self.reset_simulation())

    def _build_ui(self) -> None:
        tk = self.tk

        outer = tk.Frame(self.root, bg=self.BG, padx=14, pady=12)
        outer.pack(fill="both", expand=True)

        # Barra superior: título + ecuación POVM
        header = tk.Frame(outer, bg=self.BG)
        header.pack(fill="x", pady=(0, 10))

        tk.Label(
            header,
            text="MICELIO UNICELULAR · INFERENCIA ACTIVA POVM",
            bg=self.BG,
            fg=self.FG,
            font=("TkDefaultFont", 12, "bold"),
        ).pack(side="left")

        tk.Label(
            header,
            text="ρ' = (Mₘ ρ Mₘ†) / Tr(Mₘ† Mₘ ρ)",
            bg=self.CARD,
            fg=self.GOLD,
            padx=10,
            pady=4,
            font=("TkFixedFont", 10, "bold"),
        ).pack(side="right")

        # Cuerpo principal: placa de Petri (izquierda) + telemetría cuántica (derecha)
        body = tk.Frame(outer, bg=self.BG)
        body.pack(fill="both", expand=True)

        left_col = tk.Frame(body, bg=self.BG)
        left_col.pack(side="left", padx=(0, 14), anchor="n")

        canvas_w = self.sim.width * self.scale
        canvas_h = self.sim.height * self.scale
        canvas_wrap = tk.Frame(left_col, bg=self.BORDER, padx=1, pady=1)
        canvas_wrap.pack()

        self.canvas = tk.Canvas(
            canvas_wrap,
            width=canvas_w,
            height=canvas_h,
            bg="#090d0f",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_click)

        # Barra de controles debajo de la placa
        controls = tk.Frame(left_col, bg=self.CARD, padx=10, pady=8)
        controls.pack(fill="x", pady=(8, 0))

        self.btn_toggle = tk.Button(
            controls,
            text="Pausar",
            command=self.toggle_running,
            bg="#1f3a36",
            fg=self.FG,
            activebackground="#29514b",
            activeforeground=self.FG,
            relief="flat",
            padx=10,
            pady=4,
        )
        self.btn_toggle.pack(side="left", padx=(0, 6))

        tk.Button(
            controls,
            text="Paso",
            command=self.single_step,
            bg="#1c272e",
            fg=self.FG,
            activebackground="#2a3a44",
            activeforeground=self.FG,
            relief="flat",
            padx=8,
            pady=4,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            controls,
            text="Reiniciar",
            command=self.reset_simulation,
            bg="#1c272e",
            fg=self.FG,
            activebackground="#2a3a44",
            activeforeground=self.FG,
            relief="flat",
            padx=8,
            pady=4,
        ).pack(side="left", padx=(0, 10))

        tk.Label(controls, text="Escenario:", bg=self.CARD, fg=self.MUTED).pack(side="left")
        scen_menu = tk.OptionMenu(
            controls,
            self.scenario_var,
            "forrajeo",
            "red_vascular",
            "laberinto",
            command=lambda _v: self.reset_simulation(),
        )
        scen_menu.configure(
            bg="#1c272e",
            fg=self.FG,
            activebackground="#2a3a44",
            activeforeground=self.FG,
            highlightthickness=0,
            relief="flat",
        )
        scen_menu.pack(side="left", padx=(4, 10))

        tk.Checkbutton(
            controls,
            text="Lámpara Φ_ρ",
            variable=self.show_lamp_var,
            command=self._redraw_canvas,
            bg=self.CARD,
            fg=self.FG,
            selectcolor="#1c272e",
            activebackground=self.CARD,
            activeforeground=self.FG,
        ).pack(side="left", padx=(0, 8))

        tk.Label(controls, text="Vel:", bg=self.CARD, fg=self.MUTED).pack(side="left")
        for spd in (1, 2, 4):
            tk.Radiobutton(
                controls,
                text=f"{spd}x",
                variable=self.speed_var,
                value=spd,
                command=self._on_speed_change,
                bg=self.CARD,
                fg=self.FG,
                selectcolor="#1c272e",
                activebackground=self.CARD,
                activeforeground=self.FG,
            ).pack(side="left")

        # Herramientas de pincel interactivo
        tools = tk.Frame(left_col, bg=self.CARD, padx=10, pady=6)
        tools.pack(fill="x", pady=(6, 0))
        tk.Label(
            tools,
            text="Clic en placa:",
            bg=self.CARD,
            fg=self.MUTED,
        ).pack(side="left", padx=(0, 6))
        for val, lbl, col in (
            ("nutriente", "Nutriente", "#3dd68c"),
            ("toxina", "Toxina", "#e05b63"),
            ("obstaculo", "Obstáculo", "#90a4ae"),
        ):
            tk.Radiobutton(
                tools,
                text=lbl,
                variable=self.tool_var,
                value=val,
                bg=self.CARD,
                fg=col,
                selectcolor="#1c272e",
                activebackground=self.CARD,
                activeforeground=col,
            ).pack(side="left", padx=(0, 8))

        tk.Label(
            tools,
            text="Espacio: pausa · R: reiniciar",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 8),
        ).pack(side="right")

        # Panel derecho: telemetría POVM + matriz |rho|
        right_col = tk.Frame(body, bg=self.CARD, padx=12, pady=10, width=250)
        right_col.pack(side="left", fill="y")
        right_col.pack_propagate(False)

        tk.Label(
            right_col,
            text="OPERADOR ACTIVO (LÁMPARA Mₘ)",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 8, "bold"),
        ).pack(anchor="w")

        self.lbl_outcome = tk.Label(
            right_col,
            text="explorar",
            bg="#1b262d",
            fg=self.ACCENT,
            padx=8,
            pady=4,
            font=("TkFixedFont", 11, "bold"),
        )
        self.lbl_outcome.pack(fill="x", pady=(3, 10))

        # Barras de probabilidad de Born p(m) = Tr(M_m† M_m rho)
        tk.Label(
            right_col,
            text="PROBABILIDAD DE BORN p(m)",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 8, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.prob_bars: Dict[str, tuple] = {}
        for ch in POVM_CHANNELS:
            row = tk.Frame(right_col, bg=self.CARD)
            row.pack(fill="x", pady=2)
            lbl_name = tk.Label(
                row,
                text=f"{ch:10s}",
                bg=self.CARD,
                fg=self.FG,
                font=("TkFixedFont", 8),
                width=11,
                anchor="w",
            )
            lbl_name.pack(side="left")
            bar_bg = tk.Canvas(
                row, width=92, height=10, bg="#0d1418", highlightthickness=0
            )
            bar_bg.pack(side="left", padx=(2, 4))
            rect = bar_bg.create_rectangle(
                0, 0, 2, 10, fill=self.CHANNEL_COLORS[ch], width=0
            )
            lbl_val = tk.Label(
                row,
                text="0.00",
                bg=self.CARD,
                fg=self.MUTED,
                font=("TkFixedFont", 8),
                width=5,
                anchor="e",
            )
            lbl_val.pack(side="right")
            self.prob_bars[ch] = (bar_bg, rect, lbl_val)

        # Matriz de densidad |rho| en vivo
        tk.Label(
            right_col,
            text="MATRIZ DE DENSIDAD |ρ| (24×24)",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 8, "bold"),
        ).pack(anchor="w", pady=(10, 4))

        rho_size = self.sim.brain.dim * 7
        self.rho_canvas = tk.Canvas(
            right_col,
            width=rho_size,
            height=rho_size,
            bg="#090d0f",
            highlightthickness=1,
            highlightbackground=self.BORDER,
        )
        self.rho_canvas.pack(anchor="center")

        tk.Label(
            right_col,
            text="Oro: diagonal ρₖₖ  ·  Cian: coherencia |ρⱼₖ|",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 7),
        ).pack(anchor="center", pady=(3, 8))

        # Métricas biológicas y cuánticas
        tk.Label(
            right_col,
            text="ESTADO DEL ORGANISMO",
            bg=self.CARD,
            fg=self.MUTED,
            font=("TkDefaultFont", 8, "bold"),
        ).pack(anchor="w", pady=(2, 4))

        self.metric_labels: Dict[str, object] = {}
        metric_rows = (
            ("tick", "Paso"),
            ("cells", "Células (píxeles)"),
            ("comps", "Componentes"),
            ("energy", "Energía ATP"),
            ("absorbed", "Absorbido"),
            ("pruned", "Podadas/recicl."),
            ("surprise", "Sorpresa -ln p"),
            ("entropy", "Entropía S(ρ)"),
            ("coherence", "Coherencia l₁"),
            ("err", "‖ΣM†M - I‖"),
            ("confidence", "Confianza meta"),
            ("prediction_error", "Error predictivo"),
            ("anomaly", "Anomalía sensorial"),
            ("temperature", "Temperatura"),
        )
        for key, label in metric_rows:
            row = tk.Frame(right_col, bg=self.CARD)
            row.pack(fill="x", pady=1)
            tk.Label(
                row,
                text=label,
                bg=self.CARD,
                fg=self.MUTED,
                font=("TkDefaultFont", 8),
            ).pack(side="left")
            val_lbl = tk.Label(
                row,
                text="—",
                bg=self.CARD,
                fg=self.FG,
                font=("TkFixedFont", 8, "bold"),
            )
            val_lbl.pack(side="right")
            self.metric_labels[key] = val_lbl

    def _on_speed_change(self) -> None:
        self.steps_per_frame = max(1, int(self.speed_var.get()))

    def _on_canvas_click(self, event) -> None:
        gx = int(event.x // self.scale)
        gy = int(event.y // self.scale)
        if not (1 <= gx < self.sim.width - 1 and 1 <= gy < self.sim.height - 1):
            return
        tool = self.tool_var.get()
        if tool == "nutriente":
            self.sim.add_nutrient_patch(gx, gy)
        elif tool == "toxina":
            self.sim.add_toxin_patch(gx, gy)
        elif tool == "obstaculo":
            self.sim.add_obstacle_disk(gx, gy)
        self._redraw_canvas()

    def toggle_running(self) -> None:
        self.running = not self.running
        self.btn_toggle.configure(text="Pausar" if self.running else "Reanudar")

    def single_step(self) -> None:
        self.running = False
        self.btn_toggle.configure(text="Reanudar")
        self.sim.step()
        self._redraw_canvas()
        self._update_metrics()

    def reset_simulation(self) -> None:
        self.sim.reset(scenario=self.scenario_var.get(), seed=self.sim.seed)
        self._redraw_canvas()
        self._update_metrics()

    def _redraw_canvas(self) -> None:
        rgb = self.sim.render_rgb(show_lamp=bool(self.show_lamp_var.get()))
        upscaled = np.repeat(np.repeat(rgb, self.scale, axis=0), self.scale, axis=1)
        ppm = _rgb_to_ppm_bytes(upscaled)
        self._photo_main = self.tk.PhotoImage(data=ppm)
        if self._canvas_img_id is None:
            self._canvas_img_id = self.canvas.create_image(
                0, 0, anchor="nw", image=self._photo_main
            )
        else:
            self.canvas.itemconfigure(self._canvas_img_id, image=self._photo_main)

        rho_rgb = render_rho_heatmap_rgb(self.sim.brain.rho, cell_px=7)
        self._photo_rho = self.tk.PhotoImage(data=_rgb_to_ppm_bytes(rho_rgb))
        if self._rho_img_id is None:
            self._rho_img_id = self.rho_canvas.create_image(
                0, 0, anchor="nw", image=self._photo_rho
            )
        else:
            self.rho_canvas.itemconfigure(self._rho_img_id, image=self._photo_rho)

    def _update_metrics(self) -> None:
        rec = self.sim.brain.last_record
        if rec is not None:
            col = self.CHANNEL_COLORS.get(rec.outcome, self.ACCENT)
            policy_p = rec.policy_probs.get(rec.outcome, 0.0) if rec.policy_probs else 0.0
            self.lbl_outcome.configure(text=f"M_{rec.outcome} · π={policy_p:.2f}", fg=col)
            for ch in POVM_CHANNELS:
                bar_bg, rect, lbl_val = self.prob_bars[ch]
                prob = rec.born_probs.get(ch, 0.0)
                bar_bg.coords(rect, 0, 0, max(2, int(92 * prob)), 10)
                lbl_val.configure(text=f"{prob:0.2f}")

            self.metric_labels["surprise"].configure(text=f"{rec.surprise:.2f} nats")
            self.metric_labels["entropy"].configure(text=f"{rec.von_neumann_entropy:.2f}")
            self.metric_labels["coherence"].configure(text=f"{rec.coherence_l1:.2f}")
            self.metric_labels["err"].configure(text=f"{rec.completeness_error:.1e}")
            self.metric_labels["confidence"].configure(text=f"{rec.confidence:.2f}")
            self.metric_labels["prediction_error"].configure(text=f"{rec.prediction_error:.2f}")
            self.metric_labels["anomaly"].configure(text=f"{rec.anomaly:.2f}")
            self.metric_labels["temperature"].configure(text=f"{rec.temperature:.2f}")

        cells = int(self.sim.alive.sum())
        total_e = float(self.sim.energy[self.sim.alive].sum())
        self.metric_labels["tick"].configure(text=f"{self.sim.tick}")
        self.metric_labels["cells"].configure(text=f"{cells}")
        self.metric_labels["comps"].configure(text="1 (unicelular)")
        self.metric_labels["energy"].configure(text=f"{total_e:.1f}")
        self.metric_labels["absorbed"].configure(text=f"{self.sim.total_absorbed:.1f}")
        self.metric_labels["pruned"].configure(text=f"{self.sim.total_pruned}")

    def _loop(self) -> None:
        if self.running:
            for _ in range(self.steps_per_frame):
                self.sim.step()
            self._redraw_canvas()
            self._update_metrics()
            self._frames_rendered += 1

            if self.auto_close_after > 0 and self._frames_rendered >= self.auto_close_after:
                if self.snapshot_path:
                    self._save_frame_png(self.snapshot_path)
                self.root.destroy()
                return

        self.root.after(28, self._loop)

    def _save_frame_png(self, path: str) -> None:
        try:
            from PIL import Image

            rgb = self.sim.render_rgb(show_lamp=bool(self.show_lamp_var.get()))
            im = Image.fromarray(rgb).resize(
                (self.sim.width * self.scale, self.sim.height * self.scale),
                Image.Resampling.NEAREST,
            )
            im.save(path)
        except Exception:
            pass

    def run(self) -> None:
        self._redraw_canvas()
        self._update_metrics()
        self.root.after(30, self._loop)
        self.root.mainloop()


def run_headless(
    sim: MyceliumSimulation,
    steps: int,
    scale: int,
    show_lamp: bool,
    save_png: str = "",
    save_strip: str = "",
    save_gif: str = "",
) -> None:
    """Ejecuta la simulación en modo headless y guarda capturas/animación si se solicita."""
    strip_ticks = sorted(
        {
            1,
            max(1, steps // 8),
            max(1, steps // 4),
            max(1, steps // 2),
            max(1, (3 * steps) // 4),
            steps,
        }
    )
    strip_frames: List[tuple[int, np.ndarray]] = []
    gif_frames: List[np.ndarray] = []
    gif_stride = max(1, steps // 60)

    for step in range(1, steps + 1):
        st = sim.step()
        if step in strip_ticks:
            rec = sim.brain.last_record
            comps = sim.count_connected_components()
            print(
                f"[tick {step:4d}] células={int(st['cells']):4d} comp={comps} "
                f"ATP={st['total_energy']:6.1f} abs={st['total_absorbed']:6.1f} "
                f"podadas={sim.total_pruned:4d} "
                f"op=M_{rec.outcome if rec else '?':10s} "
                f"S(ρ)={st['entropy']:.2f} coh={st['coherence']:.2f}"
            )
            strip_frames.append((step, sim.render_rgb(show_lamp=show_lamp)))
        if save_gif and (step == 1 or step % gif_stride == 0 or step == steps):
            gif_frames.append(sim.render_rgb(show_lamp=show_lamp))

    if save_png or save_strip or save_gif:
        from PIL import Image, ImageDraw

        if save_png:
            rgb = sim.render_rgb(show_lamp=show_lamp)
            im = Image.fromarray(rgb).resize(
                (sim.width * scale, sim.height * scale),
                Image.Resampling.NEAREST,
            )
            im.save(save_png)
            print(f"Imagen final guardada en: {save_png}")

        if save_strip and strip_frames:
            cell_w = sim.width * 2
            cell_h = sim.height * 2
            cols = 3
            rows = (len(strip_frames) + cols - 1) // cols
            pad = 10
            label_h = 22
            sheet = Image.new(
                "RGB",
                (cols * cell_w + (cols + 1) * pad, rows * (cell_h + label_h) + (rows + 1) * pad),
                (12, 17, 20),
            )
            draw = ImageDraw.Draw(sheet)
            for idx, (t_idx, frame_rgb) in enumerate(strip_frames):
                r, c = divmod(idx, cols)
                ox = pad + c * (cell_w + pad)
                oy = pad + r * (cell_h + label_h + pad)
                tile = Image.fromarray(frame_rgb).resize(
                    (cell_w, cell_h), Image.Resampling.NEAREST
                )
                sheet.paste(tile, (ox, oy + label_h))
                draw.text((ox + 4, oy + 4), f"Tick {t_idx}", fill=(224, 236, 240))
            sheet.save(save_strip)
            print(f"Secuencia evolutiva guardada en: {save_strip}")

        if save_gif and gif_frames:
            pil_frames = [
                Image.fromarray(f).resize(
                    (sim.width * 3, sim.height * 3), Image.Resampling.NEAREST
                )
                for f in gif_frames
            ]
            pil_frames[0].save(
                save_gif,
                save_all=True,
                append_images=pil_frames[1:],
                duration=75,
                loop=0,
            )
            print(f"Animación GIF guardada en: {save_gif}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Simulación gráfica de hongo de Micelio unicelular con operadores POVM."
    )
    parser.add_argument(
        "--scenario",
        choices=("forrajeo", "red_vascular", "laberinto"),
        default="forrajeo",
        help="Escenario inicial de nutrientes, toxinas y obstáculos.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Semilla aleatoria.")
    parser.add_argument(
        "--selection-mode", choices=("hybrid", "born"), default="hybrid",
        help="Política híbrida adaptativa o selección directa por Born (baseline).",
    )
    parser.add_argument("--width", type=int, default=160, help="Ancho en píxeles-célula.")
    parser.add_argument("--height", type=int, default=120, help="Alto en píxeles-célula.")
    parser.add_argument(
        "--scale",
        type=int,
        default=4,
        help="Factor de escalado de pantalla por píxel-célula.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Ejecutar sin ventana Tkinter (ideal para pruebas o exportación).",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=480,
        help="Número de pasos a ejecutar en modo --headless.",
    )
    parser.add_argument("--no-lamp", action="store_true", help="Ocultar halo de lámpara POVM.")
    parser.add_argument("--save-png", default="", help="Guardar imagen PNG final (headless).")
    parser.add_argument("--save-strip", default="", help="Guardar mosaico evolutivo PNG (headless).")
    parser.add_argument("--save-gif", default="", help="Guardar animación GIF (headless).")
    parser.add_argument(
        "--auto-close-after",
        type=int,
        default=0,
        help="Cerrar automáticamente la ventana GUI tras N cuadros (para pruebas).",
    )
    parser.add_argument(
        "--snapshot-path",
        default="",
        help="Ruta opcional para guardar un PNG al cerrar con --auto-close-after.",
    )
    args = parser.parse_args(argv)

    sim = MyceliumSimulation(
        width=args.width,
        height=args.height,
        scenario=args.scenario,
        seed=args.seed,
        selection_mode=args.selection_mode,
    )

    if args.headless:
        run_headless(
            sim=sim,
            steps=args.steps,
            scale=args.scale,
            show_lamp=not args.no_lamp,
            save_png=args.save_png,
            save_strip=args.save_strip,
            save_gif=args.save_gif,
        )
        return

    app = MyceliumGUIApp(
        sim=sim,
        scale=args.scale,
        auto_close_after=args.auto_close_after,
        snapshot_path=args.snapshot_path,
    )
    app.run()


if __name__ == "__main__":
    main()
