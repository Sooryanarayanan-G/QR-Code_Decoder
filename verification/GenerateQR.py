import qrcode
import sys

# Generated QR spec
# 1. Version v
# 2. Error correction level e
# 3. No quiet zone around the qr code
# 4. No data overflow check and version upgrading
# 5. Written to a text file as 1s and 0s without spaces, each row separated by a newline

if (len(sys.argv) != 4):
    print("Usage: python3 GenerateQR.py <Version> <Error-correction-lvl> <Data>")
    exit(1)

v = int(sys.argv[1])
e = (sys.argv[2]).lower()
data = sys.argv[3]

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

# QR image for testing
image = qr.make_image()

filename = data + "_" + "v" + str(v) + "_" + e +".txt"
filenameImg = data + "_" + "v" + str(v) + "_" + e + ".png"

image.save(filenameImg)

with open(filename, "w") as file:
    for r in matrix:
        for c in r:
            file.write(str(c))
        file.write("\n")
