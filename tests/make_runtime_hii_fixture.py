"""Generate the shortened fixed-size package used by runtime_hii_probe.c."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hii_strings import parse_package, rebuild_package


def make_fixture() -> bytes:
    body = b"".join(b"\x14" + text.encode("utf-16le") + b"\0\0" for text in
                    ["English", "Original long string with plenty of reserved bytes"]) + b"\0"
    length = 52 + len(body)
    header = (length.to_bytes(3, "little") + b"\x04" +
              (52).to_bytes(4, "little") * 2 + bytes(32) + b"\x01\0en-US\0")
    source = header + body
    return rebuild_package(source, parse_package(source, 0), {2: "Short"}, "en-US",
                           preserve_width=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    fixture = make_fixture()
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("static const UINT8 gProbeRebuiltPackage[] = {" +
                      ",".join(f"0x{byte:02x}" for byte in fixture) + "};\n", encoding="ascii")


if __name__ == "__main__":
    main()
