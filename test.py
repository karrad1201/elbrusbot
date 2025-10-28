import zlib
import base62

data = "auth_ЫВЫВЫВЫВЫВЫВЫВЫВВЫ_DSDSBDJHLASHDsadasdasdasdaWSDSADASDASDASDADSADsdasdasJ_FSFDSF_42"
print(len(data))
compressed = zlib.compress(data.encode())
encoded = base62.encodebytes(compressed)  # Например: "3yQ5tKjF4d"
print(encoded)
print(len(encoded))
decoded = zlib.decompress(base62.decodebytes(encoded)).decode()
print(decoded)