import os
import subprocess
import numpy as np
import pywt
from PIL import Image

INPUT_IMAGE = "/workspaces/Video-codification/source_img/Cattleya_Tosapol_Spot_x_Aclandiae.png"
OUTPUT_DIR = "/workspaces/Video-codification/outputs"


class ColorTranslator():
    #Source for formulas: https://sisoog.com/wp-content/uploads/2020/05/ycbcr2rgb.pdf
    def rgb_to_yuv(self, color):
        y = 0.257 * color[0] + 0.504 * color[1] + 0.098 * color[2] + 16
        Cb = -0.148 * color[0] - 0.291 * color[1] + 0.439 * color[2] + 128
        Cr = 0.439 * color[0] - 0.368 * color[1] - 0.071 * color[2] + 128

        yuv_value = [y, Cb, Cr]

        return yuv_value

    def yuv_to_rgb(self, yuv_value):
        r = 1.164 * (yuv_value[0] - 16) + 1.596 * (yuv_value[2] - 128)
        g = 1.164 * (yuv_value[0] - 16) - 0.813 * (yuv_value[2] - 128) - 0.392 * (yuv_value[1] - 128)
        b = 1.164 * (yuv_value[0] - 16) + 2.017 * (yuv_value[1] - 128)
        rgb = [r, g, b]

        return rgb

    def resize(self, input_path, output_path, factor, algorithm="bicubic"):
        subprocess.run(["ffmpeg", "-y", "-i", input_path,
                        "-vf", f"scale=iw/{factor}:ih/{factor}",
                        "-sws_flags", algorithm, output_path])

    def zigzag(self, matrix):
        # sort the positions by diagonal (i + j), on odd diagonals we go
        # down and on even ones we go up
        positions = [(i, j) for i in range(8) for j in range(8)]
        order = sorted(positions, key=lambda p: (
            p[0] + p[1], p[0] if (p[0] + p[1]) % 2 == 1 else p[1]))
        return [int(matrix[i][j]) for i, j in order]

    def inverse_zigzag(self, values):
        positions = [(i, j) for i in range(8) for j in range(8)]
        order = sorted(positions, key=lambda p: (
            p[0] + p[1], p[0] if (p[0] + p[1]) % 2 == 1 else p[1]))
        matrix = np.zeros((8, 8), dtype=int)
        for v, (i, j) in zip(values, order):
            matrix[i, j] = v
        return matrix

    def rle(self, values):
        pairs = []
        zeros = 0
        for v in values:
            if v == 0:
                zeros += 1
            else:
                pairs.append((zeros, v))
                zeros = 0
        if zeros > 0:
            pairs.append((0, 0))
        return pairs

    def inverse_rle(self, pairs):
        values = []
        for zeros, v in pairs:
            if (zeros, v) == (0, 0):
                break
            values += [0] * zeros + [v]
        return values + [0] * (64 - len(values))


class DCT():
    # standard JPEG luminance table
    Q50 = np.array([[16, 11, 10, 16, 24, 40, 51, 61],
                    [12, 12, 14, 19, 26, 58, 60, 55],
                    [14, 13, 16, 24, 40, 57, 69, 56],
                    [14, 17, 22, 29, 51, 87, 80, 62],
                    [18, 22, 37, 56, 68, 109, 103, 77],
                    [24, 35, 55, 64, 81, 104, 113, 92],
                    [49, 64, 78, 87, 103, 121, 120, 101],
                    [72, 92, 95, 98, 112, 100, 103, 99]])

    def __init__(self, quality=50):
        # DCT-II as a matrix: dct(X) = C X C^T
        # https://en.wikipedia.org/wiki/Discrete_cosine_transform
        self.C = np.zeros((8, 8))
        for k in range(8):
            for x in range(8):
                alpha = np.sqrt(1 / 8) if k == 0 else np.sqrt(2 / 8)
                self.C[k, x] = alpha * np.cos((2 * x + 1) * k * np.pi / 16)

        # scale the table with the quality like libjpeg does
        if quality < 50:
            scale = 5000 / quality
        else:
            scale = 200 - 2 * quality
        self.Q = np.clip(np.floor((self.Q50 * scale + 50) / 100), 1, 255)

    def dct(self, block):
        return self.C @ block @ self.C.T

    def idct(self, coefs):
        return self.C.T @ coefs @ self.C

    def encode(self, block):
        return np.round(self.dct(block - 128) / self.Q).astype(int)

    def decode(self, quantized):
        return self.idct(quantized * self.Q) + 128


class DWT():
    # bior4.4 is the 9/7 wavelet used by JPEG2000
    def encode(self, img):
        LL, (LH, HL, HH) = pywt.dwt2(img, "bior4.4")
        return LL, LH, HL, HH

    def decode(self, LL, LH, HL, HH):
        return pywt.idwt2((LL, (LH, HL, HH)), "bior4.4")

translator = ColorTranslator()
yuv = translator.rgb_to_yuv([245, 100, 50])
print(yuv)
print(translator.yuv_to_rgb(yuv))

for algorithm in ["bicubic", "neighbor", "bilinear", "lanczos"]:
    for factor in [2, 4, 8]:
        output_path = f"{OUTPUT_DIR}/orchid_{algorithm}_{factor}.png"
        translator.resize(INPUT_IMAGE, output_path, factor, algorithm)

m = np.arange(64).reshape(8, 8)
print(translator.zigzag(m))
print(translator.inverse_zigzag(translator.zigzag(m)))

img = np.array(Image.open(INPUT_IMAGE).convert("L"), dtype=float)
block = img[200:208, 632:640]  # petal with spots
for quality in [90, 50, 10]:
    print("quality", quality)
    print(DCT(quality).encode(block))

values = translator.zigzag(DCT(50).encode(block))
pairs = translator.rle(values)
print(values)
print(pairs)
print(translator.inverse_rle(pairs) == values)

for quality in [10, 50, 90]:
    dct = DCT(quality)
    # encode: 8x8 blocks -> dct + quantization -> zigzag -> rle
    blocks = []
    for r in range(0, img.shape[0], 8):
        for c in range(0, img.shape[1], 8):
            q = dct.encode(img[r:r + 8, c:c + 8])
            blocks.append(translator.rle(translator.zigzag(q)))
    # decode: the same steps backwards
    decoded = np.zeros(img.shape)
    i = 0
    for r in range(0, img.shape[0], 8):
        for c in range(0, img.shape[1], 8):
            values = translator.inverse_rle(blocks[i])
            q = translator.inverse_zigzag(values)
            decoded[r:r + 8, c:c + 8] = dct.decode(q)
            i += 1
    decoded = np.clip(np.round(decoded), 0, 255)
    Image.fromarray(decoded.astype(np.uint8)).save(
        f"{OUTPUT_DIR}/mini_jpeg_q{quality}.png")
    n_pairs = sum(len(b) for b in blocks)
    mse = np.mean((img - decoded) ** 2)
    print(f"quality {quality}: {n_pairs} rle pairs, "
            f"psnr {10 * np.log10(255 ** 2 / mse):.2f}")

gray_path = f"{OUTPUT_DIR}/orchid_gray.png"
Image.fromarray(img.astype(np.uint8)).save(gray_path)
for q in [2, 10, 31]:
    output_path = f"{OUTPUT_DIR}/ffmpeg_q{q}.jpg"
    subprocess.run(["ffmpeg", "-y", "-i", gray_path,
                    "-q:v", str(q), output_path])
    decoded = np.array(Image.open(output_path).convert("L"),
                        dtype=float)
    mse = np.mean((img - decoded) ** 2)
    print(f"ffmpeg q{q}: {os.path.getsize(output_path)} bytes, "
            f"psnr {10 * np.log10(255 ** 2 / mse):.2f}")

LL, LH, HL, HH = DWT().encode(img)
top = np.hstack([LL / 2, np.abs(HL) * 4])
bottom = np.hstack([np.abs(LH) * 4, np.abs(HH) * 4])
subbands = np.clip(np.vstack([top, bottom]), 0, 255).astype(np.uint8)
Image.fromarray(subbands).save(f"{OUTPUT_DIR}/subbands.png")
print(np.abs(DWT().decode(LL, LH, HL, HH) - img).max()) 
