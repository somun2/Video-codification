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

translator = ColorTranslator()
rgb = [245,100,50]
yuv = translator.rgb_to_yuv(rgb)
print(yuv)
rgb2 = translator.yuv_to_rgb(yuv)
print(rgb2)