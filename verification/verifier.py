import sys
import zxingcpp
from PIL import Image

SCALE = 8
BORDER = 4

def read_matrix(path):
    with open(path) as f:
        rows = [line.strip() for line in f if line.strip()]
    return [[int(c) for c in row] for row in rows]

def matrix_to_image(m):
    n = len(m)
    size = (n + 2 * BORDER) * SCALE
    img = Image.new("L", (size, size), 255)
    px = img.load()
    for r in range(n):
        for c in range(n):
            if m[r][c] == 1:
                for dy in range(SCALE):
                    for dx in range(SCALE):
                        px[(c + BORDER) * SCALE + dx,
                           (r + BORDER) * SCALE + dy] = 0
    return img


matrix = read_matrix(sys.argv[1])
results = zxingcpp.read_barcodes(matrix_to_image(matrix))
if results:
    sys.stdout.write(results[0].text)