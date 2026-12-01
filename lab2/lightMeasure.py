# lightMeasure.py — снимок спектра с постоянными настройками камеры
#   python3 lightMeasure.py white-tungsten 50000
#   (имя снимка без .png, выдержка в микросекундах)
import os
import subprocess
import sys

import imageio

if len(sys.argv) != 3:
    print("Использование: python3 lightMeasure.py <имя> <выдержка, мкс>")
    sys.exit(1)

name = sys.argv[1]       # имя снимка без .png
shutter = sys.argv[2]    # выдержка, мкс (строкой, как нужно для raspistill)

os.makedirs("data", exist_ok=True)
fileName = "data/" + name + ".png"

# Всё, кроме выдержки и имени, зафиксировано: усиление ISO 100,
# автобаланс белого выключен, усиление красного и синего 1.5
subprocess.run(["raspistill", "-n", "-t", "1000", "-w", "2560", "-h", "1440", "-rot", "180",
                "-ss", shutter, "-ISO", "100", "-awb", "off", "-awbg", "1.5,1.5",
                "-e", "png", "-o", fileName], check=True)

# Оставляем только R, G, B (четвёртый канал служебный)
photo = imageio.imread(fileName)[:, :, :3]
top = photo.max(axis=(0, 1))
print("%s: R=%d G=%d B=%d (выдержка %s мкс)" % (name, top[0], top[1], top[2], shutter))

if (top == 255).any():
    print("ВНИМАНИЕ: пересвет (255)! Уменьшите выдержку вдвое.")
elif top.max() < 150:
    print("Сигнал слабый (максимум < 150): выдержку можно увеличить.")
else:
    print("OK: максимум в диапазоне 150–220, пересвета нет.")
