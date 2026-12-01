# lightProcessing.py — калибровка по длине волны, интенсивности и альбедо
# Лежит рядом с lightFunctions.py. Запуск: python3 lightProcessing.py
import os

import imageio
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import find_peaks

import lightFunctions as light

# ---------------- настройки ----------------
dataPath = "data/"        # папка со снимками (в репозитории: "light/data/")
plotsPath = "plots/"      # папка для графиков (в репозитории: "light/plots/")
BASE_SHUTTER = 50000      # выдержка, подобранная на белом листе (мкс)
MERCURY_REFERENCE = [435.8, 487.7, 546.1, 611.6]   # нм, опорные линии

# Номера пикселей четырёх опорных пиков. Для данных примера — около 60, 142, 228, 344.
# Для своих снимков впишите значения, снятые с графика mercury.png.
# Если оставить None — возьмутся найденные скриптом автоматически (+1 балл).
MANUAL_PIXELS = None      # например: [60, 142, 228, 344]

WL_MIN, WL_MAX = 430, 650  # рабочий диапазон длин волн для графиков, нм
USE_TONE_CURVE = True     # пересчёт по тоновой кривой (+1 балл), нужны lin-*.png

os.makedirs(plotsPath, exist_ok=True)


# ---------------- чтение снимков ----------------
def readRGB(photoName, g=None):
    """Средние по столбцам обрезки значения каналов: массив (строки, 3).
    Если задана функция g, она применяется к каждому пикселю до усреднения."""
    photo = light.straighten(imageio.imread(photoName))
    cut = photo[light.ROWS, light.COLS, 0:3]
    if g is not None:
        cut = g(cut)
    return cut.mean(axis=1)


def toLuma(rgb):
    return 0.2989 * rgb[:, 0] + 0.5866 * rgb[:, 1] + 0.1144 * rgb[:, 2]


# ---------------- 1. калибровка по длине волны ----------------
def findMercuryPeaks(rgb):
    """Автоматический поиск четырёх опорных пиков. Обязательно проверьте глазами по графику!"""
    red, green, blue = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    luma = toLuma(rgb)
    # 546,1 нм — самый яркий пик
    p546 = int(np.argmax(luma))
    # 435,8 нм — максимум синего канала левее зелёной линии
    lo = max(p546 - 220, 0)
    p436 = lo + int(np.argmax(blue[lo:max(p546 - 100, lo + 1)]))
    # 487,7 нм — пик, видный и в синем, и в зелёном каналах одновременно
    lo, hi = max(p546 - 130, 0), p546 - 40
    p488 = lo + int(np.argmax(np.minimum(blue[lo:hi], green[lo:hi])))
    # 611,6 нм — максимум красного канала правее зелёной линии
    lo = p546 + 60
    p612 = lo + int(np.argmax(red[lo:]))
    return [p436, p488, p546, p612]


mercuryRGB = readRGB(dataPath + "white-mercury.png")
# графики трёх каналов по номерам пикселей (откройте mercury.png, чтобы проверить пики)
light.readIntensity(dataPath + "white-mercury.png", plotsPath + "mercury.png",
                    "ртутная лампа", "белый лист")

autoPixels = findMercuryPeaks(mercuryRGB)
print("Пики, найденные автоматически (пиксели):", autoPixels)

# дополнительная проверка через scipy: сколько вообще пиков в синем канале
blueAll, _ = find_peaks(mercuryRGB[:, 2], prominence=20)
print("Пики синего канала (find_peaks, prominence=20):", blueAll)

pixels = MANUAL_PIXELS if MANUAL_PIXELS is not None else autoPixels
print("Используемые пиксели:", pixels)

fit = np.polyfit(pixels, MERCURY_REFERENCE, 1)
print("Калибровка: lambda = %.4f * pixel + %.2f нм (%.3f нм на пиксель)" % (fit[0], fit[1], fit[0]))

residuals = np.array(MERCURY_REFERENCE) - np.polyval(fit, pixels)
print("Невязки по опорным точкам, нм:", np.round(residuals, 2))

nPix = len(mercuryRGB)
wavelength = np.polyval(fit, np.arange(nPix))
print("Диапазон камеры: %.0f – %.0f нм" % (wavelength[0], wavelength[-1]))

# проверочные пики: жёлтый дублет ≈ 579 нм и ступенька красного ≈ 590 нм
for lam in (579, 590):
    print("Длине волны %d нм соответствует пиксель ≈ %.0f" % (lam, (lam - fit[1]) / fit[0]))

# график калибровки
plt.figure(figsize=(7, 5), dpi=150)
plt.plot(pixels, MERCURY_REFERENCE, "ko", label="опорные линии ртути")
xs = np.arange(nPix)
plt.plot(xs, np.polyval(fit, xs), "-",
         label="λ = %.3f·N + %.1f нм" % (fit[0], fit[1]))
plt.xlabel("Номер пикселя")
plt.ylabel("Длина волны, нм")
plt.title("Калибровка спектрометра по линиям ртути")
plt.grid(True)
plt.legend()
plt.savefig(plotsPath + "calibration.png")


# ---------------- 2. тоновая кривая (+1 балл) ----------------
def fitToneCurve(base):
    """g(v) = a*x + b*x^2 + c*x^3, x = v/255, g(0)=0, g(128)=1.
    Условие: свет вырос вдвое при удвоении выдержки, g(v_2t) = 2 g(v_t)."""
    exps = [base // 4, base // 2, base, base * 2]
    cuts = [readRGB(dataPath + "lin-%d.png" % e) for e in exps]
    v1 = np.concatenate([c.ravel() for c in cuts[:-1]])
    v2 = np.concatenate([c.ravel() for c in cuts[1:]])
    ok = (v2 < 250) & (v1 > 3)            # без пересвета и без самого тёмного шума
    v1, v2 = v1[ok] / 255, v2[ok] / 255

    def f(x):
        x = np.asarray(x, dtype=float)
        return np.stack([x, x ** 2, x ** 3], axis=-1)

    A = f(v2) - 2 * f(v1)                  # хотим A·c ≈ 0
    d = f(128 / 255)                       # условие нормировки d·c = 1
    M = np.linalg.inv(A.T @ A)
    c = M @ d / (d @ M @ d)                # МНК с условием (множитель Лагранжа)
    print("Тоновая кривая: коэффициенты (a, b, c) =", np.round(c, 3))

    def g(v):
        x = np.asarray(v, dtype=float) / 255
        return c[0] * x + c[1] * x ** 2 + c[2] * x ** 3

    return g


g = None
if USE_TONE_CURVE:
    try:
        g = fitToneCurve(BASE_SHUTTER)
        vv = np.arange(256)
        plt.figure(figsize=(6, 5), dpi=150)
        plt.plot(vv, g(vv), "b-")
        plt.xlabel("Значение пикселя v")
        plt.ylabel("Свет g(v), отн. ед.")
        plt.title("Тоновая кривая камеры")
        plt.grid(True)
        plt.savefig(plotsPath + "tone_curve.png")
    except FileNotFoundError:
        print("Снимки lin-*.png не найдены — пересчёт по тоновой кривой пропущен.")
        g = None


# ---------------- 3. интенсивности и альбедо ----------------
colors = ["white", "red", "yellow", "green", "blue"]
names = {"white": "белый", "red": "красный", "yellow": "жёлтый", "green": "зелёный", "blue": "синий"}
lineColor = {"white": "w", "red": "r", "yellow": "gold", "green": "g", "blue": "b"}


def loadSeries(suffix, gfun=None):
    return {c: toLuma(readRGB(dataPath + "%s-%s.png" % (c, suffix), gfun)) for c in colors}


def plotIntensities(series, fileName, title):
    plt.figure(figsize=(10, 5), dpi=150)
    ax = plt.gca()
    ax.set_facecolor("lightgrey")
    for c in colors:
        plt.plot(wavelength, series[c], lineColor[c], label=names[c] + " лист", linewidth=2)
    plt.xlim(WL_MIN, WL_MAX)
    plt.xlabel("Длина волны, нм")
    plt.ylabel("Интенсивность, отн. ед.")
    plt.title(title)
    plt.legend()
    plt.savefig(fileName)


def albedoOf(series):
    whiteSafe = np.maximum(series["white"], 1)        # защита от деления на ноль, копия
    return {c: series[c] / whiteSafe for c in colors}


def plotAlbedos(alb, fileName, title):
    plt.figure(figsize=(10, 5), dpi=150)
    ax = plt.gca()
    ax.set_facecolor("lightgrey")
    for c in colors:
        plt.plot(wavelength, alb[c], lineColor[c], label=names[c] + " лист", linewidth=2)
    plt.xlim(WL_MIN, WL_MAX)
    plt.ylim(0, 1.2)
    plt.xlabel("Длина волны, нм")
    plt.ylabel("Альбедо")
    plt.title(title)
    plt.legend()
    plt.grid(True)
    plt.savefig(fileName)


def printMaxima(alb, label):
    mask = (wavelength >= WL_MIN) & (wavelength <= WL_MAX)
    print("Максимумы альбедо (%s):" % label)
    for c in colors[1:]:
        i = np.argmax(np.where(mask, alb[c], -1))
        print("  %s: %.2f на %.0f нм" % (names[c], alb[c][i], wavelength[i]))


# по снимкам PNG как есть
tungsten = loadSeries("tungsten")
plotIntensities(tungsten, plotsPath + "intensities.png",
                "Интенсивность света лампы накаливания, отражённого от листов")
albedo = albedoOf(tungsten)
plotAlbedos(albedo, plotsPath + "albedos.png", "Альбедо цветных листов (по снимкам как есть)")
printMaxima(albedo, "как есть")

# проверка стабильности установки: белый в начале и в конце серии
if os.path.exists(dataPath + "white-tungsten-repeat.png"):
    repeat = toLuma(readRGB(dataPath + "white-tungsten-repeat.png"))
    mask = (wavelength >= WL_MIN) & (wavelength <= WL_MAX) & (tungsten["white"] > 20)
    ratio = repeat[mask] / tungsten["white"][mask]
    print("white-repeat / white: среднее %.3f, разброс ±%.3f" % (ratio.mean(), ratio.std()))

# с пересчётом по тоновой кривой
if g is not None:
    tungstenLin = loadSeries("tungsten", g)
    albedoLin = albedoOf(tungstenLin)
    plotAlbedos(albedoLin, plotsPath + "albedos_tone.png", "Альбедо после пересчёта по тоновой кривой")
    printMaxima(albedoLin, "после тоновой кривой")

# необязательно: сравнение двух ламп (если снимали светодиод)
if os.path.exists(dataPath + "white-led.png"):
    led = loadSeries("led", g)
    albedoLed = albedoOf(led)
    albedoTung = albedoOf(tungstenLin) if g is not None else albedo
    plt.figure(figsize=(10, 5), dpi=150)
    for c in colors[1:]:
        plt.plot(wavelength, albedoTung[c], lineColor[c], label=names[c] + ", накаливания")
        plt.plot(wavelength, albedoLed[c], lineColor[c], linestyle="--", label=names[c] + ", светодиод")
    plt.xlim(WL_MIN, WL_MAX)
    plt.ylim(0, 1.2)
    plt.xlabel("Длина волны, нм")
    plt.ylabel("Альбедо")
    plt.title("Альбедо под двумя лампами")
    plt.grid(True)
    plt.legend(ncol=2, fontsize=7)
    plt.savefig(plotsPath + "albedos_two_lamps.png")

plt.show()
