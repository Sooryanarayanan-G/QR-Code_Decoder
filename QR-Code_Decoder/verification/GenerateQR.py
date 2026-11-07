import qrcode
import os
import sys
import random

# Generated QR spec
# 1. Version v
# 2. Error correction level e
# 3. No quiet zone around the qr code
# 4. No data overflow check and version upgrading
# 5. Written to a text file as 1s and 0s without spaces, each row separated by a newline
# 6. Added a directory to be saved in.
# 7. Random error in qrs


# Reproducible corpus: QR_SEED=<int> seeds the error positions per (version, level, message, error%)

if (len(sys.argv) != 6):
    print("Usage: python3 GenerateQR.py <Version> <Error-correction-lvl> <Data> <Error-Percent> <Output-Dir>")
    exit(1)

v = int(sys.argv[1])
e = (sys.argv[2]).lower()
data = sys.argv[3]
ep = float(sys.argv[4])
outputDir = sys.argv[5]
if os.environ.get("QR_SEED"):
    random.seed(f"{os.environ['QR_SEED']}-{v}-{e}-{data}-{ep}")

txtOutput = os.path.join(outputDir, "txts")
imgOutput = os.path.join(outputDir, "imgs")
os.makedirs(txtOutput, exist_ok=True)
os.makedirs(imgOutput, exist_ok=True)

eclDict = {
    "l": qrcode.constants.ERROR_CORRECT_L,
    "m": qrcode.constants.ERROR_CORRECT_M,
    "q": qrcode.constants.ERROR_CORRECT_Q,
    "h": qrcode.constants.ERROR_CORRECT_H
}

ecl = eclDict.get(e)

qr = qrcode.QRCode(version=v, error_correction=ecl, border=0)
qr.add_data(data)
qr.make()

matrix = qr.get_matrix()
matrix = [[1 if i else 0 for i in j] for j in matrix]

# Random errors
n = len(matrix)
nModules = n * n
nErrors = round(nModules * ep / 100)

positions = random.sample(range(nModules), nErrors)

for pos in positions:
    r = pos // n
    c = pos % n
    matrix[r][c] ^= 1
    qr.modules[r][c] = not qr.modules[r][c]
    
# QR image for testing
image = qr.make_image()

filename = os.path.join(txtOutput, f"{data}_v{v}_{e}_err{ep}.txt")
filenameImg = os.path.join(imgOutput, f"{data}_v{v}_{e}_err{ep}.png")

image.save(filenameImg)

with open(filename, "w") as file:
    for r in matrix:
        for c in r:
            file.write(str(c))
        file.write("\n")
