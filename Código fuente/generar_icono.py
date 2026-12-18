"""Genera el icono náutico original del instalador de Crosswave."""

from pathlib import Path

from PIL import Image, ImageDraw


def main():
    lienzo = Image.new("RGBA", (512, 512))
    dibujo = ImageDraw.Draw(lienzo)
    dibujo.rounded_rectangle((24, 24, 488, 488), 92, fill="#102844", outline="#4aa8bd", width=14)
    dibujo.arc((94, 102, 418, 426), 198, 342, fill="#567f9c", width=13)
    dibujo.line([(91, 368), (165, 343), (238, 367), (308, 343), (382, 367), (421, 352)],
                fill="#54dfd1", width=20, joint="curve")
    dibujo.arc((142, 166, 370, 330), 0, 180, fill="#e1f4fa", width=19)
    dibujo.line([(256, 126), (256, 314)], fill="#e1f4fa", width=21)
    dibujo.line([(211, 207), (301, 207)], fill="#e1f4fa", width=17)
    dibujo.ellipse((229, 107, 283, 161), outline="#e1f4fa", width=14)
    dibujo.polygon([(130, 245), (166, 229), (160, 271)], fill="#e1f4fa")
    dibujo.polygon([(382, 245), (346, 229), (352, 271)], fill="#e1f4fa")
    dibujo.polygon([(353, 123), (365, 143), (387, 153), (365, 163), (353, 183), (344, 163),
                    (322, 153), (344, 143)], fill="#ffcf83")
    lienzo = lienzo.resize((256, 256), Image.Resampling.LANCZOS)
    lienzo.save(Path(__file__).with_name("crosswave.ico"),
                sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    main()
