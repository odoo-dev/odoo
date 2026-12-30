from reportlab.graphics.barcode.ecc200datamatrix import ECC200DataMatrix


def patch_module():
    original_encode_c40_char = ECC200DataMatrix._encode_c40_char

    def _encode_c40_char(self, char):
        # The C40 shift 2 set has no digits: `:` (15) directly follows `/` (14).
        # reportlab does not skip them, so `:;<=>?@` are encoded 10 values too
        # high, e.g. `:` is scanned as `^`.
        if ':' <= char <= '@':
            return [1, ord(char) - 43]
        return original_encode_c40_char(self, char)

    ECC200DataMatrix._encode_c40_char = _encode_c40_char
