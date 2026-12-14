"""Read the game's Python 3.6 marshal without creating/executing code objects."""
from dataclasses import dataclass, field
import struct


@dataclass
class Code:
    argcount: int = 0
    kwonly: int = 0
    nlocals: int = 0
    stack: int = 0
    flags: int = 0
    extra: int = 0
    code: bytes = b""
    consts: tuple = ()
    names: tuple = ()
    varnames: tuple = ()
    freevars: tuple = ()
    cellvars: tuple = ()
    filename: str = ""
    name: str = ""
    firstline: int = 0
    lnotab: bytes = b""


_NULL = object()


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.refs = []
        self.interned = []

    def take(self, count):
        if count < 0 or self.pos + count > len(self.data):
            raise ValueError("Marshal read past end at %d" % self.pos)
        value = self.data[self.pos:self.pos+count]
        self.pos += count
        return value

    def u8(self):
        return self.take(1)[0]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def load(self):
        start = self.pos
        flag = self.u8()
        kind = chr(flag & 127)
        ref = len(self.refs) if flag & 128 else None
        if ref is not None:
            self.refs.append(None)
        if kind == "r":
            result = self.refs[self.i32()]
        elif kind == "R":
            result = self.interned[self.i32()]
        elif kind in ("N", "F", "T", "S", ".", "0"):
            result = {"N": None, "F": False, "T": True, "S": StopIteration,
                      ".": Ellipsis, "0": _NULL}[kind]
        elif kind == "i":
            result = self.i32()
        elif kind == "I":
            result = struct.unpack("<q", self.take(8))[0]
        elif kind == "l":
            count = self.i32()
            result = sum(struct.unpack("<H", self.take(2))[0] << (15*i)
                         for i in range(abs(count)))
            if count < 0:
                result = -result
        elif kind in ("f", "g"):
            result = (float(self.take(self.u8()).decode("ascii")) if kind == "f"
                      else struct.unpack("<d", self.take(8))[0])
        elif kind in ("x", "y"):
            if kind == "x":
                result = complex(float(self.take(self.u8())), float(self.take(self.u8())))
            else:
                result = complex(*struct.unpack("<dd", self.take(16)))
        elif kind in ("s", "t", "u", "a", "A", "z", "Z"):
            size = self.u8() if kind in ("z", "Z") else self.i32()
            raw = self.take(size)
            result = raw if kind == "s" else raw.decode("utf8", errors="surrogatepass")
            if kind == "t":
                self.interned.append(result)
        elif kind in ("(", ")", "[", "<", ">"):
            count = self.u8() if kind == ")" else self.i32()
            seq = []
            if ref is not None:
                self.refs[ref] = seq
            seq.extend(self.load() for _ in range(count))
            result = (tuple(seq) if kind in ("(", ")") else set(seq) if kind == "<"
                      else frozenset(seq) if kind == ">" else seq)
        elif kind == "{":
            result = {}
            if ref is not None:
                self.refs[ref] = result
            while True:
                key = self.load()
                if key is _NULL:
                    break
                result[key] = self.load()
        elif kind == "c":
            result = Code()
            if ref is not None:
                self.refs[ref] = result
            (result.argcount, result.kwonly, result.nlocals, result.stack,
             result.flags, result.extra) = struct.unpack("<6i", self.take(24))
            for attr in ("code", "consts", "names", "varnames", "freevars",
                         "cellvars", "filename", "name"):
                setattr(result, attr, self.load())
            result.firstline = self.i32()
            result.lnotab = self.load()
        else:
            raise ValueError("Unknown marshal tag %r at %d" % (kind, start))
        if ref is not None:
            self.refs[ref] = result
        return result


def parse_pyc(data):
    if data[:4] != bytes.fromhex("330d0d0a"):
        raise ValueError("Unsupported pyc magic")
    reader = Reader(data[12:])
    result = reader.load()
    if reader.pos != len(reader.data):
        raise ValueError("Unconsumed marshal data: %d" % (len(reader.data)-reader.pos))
    if not isinstance(result, Code):
        raise ValueError("Top-level code object missing")
    return result


def walk_codes(code):
    yield code
    for value in code.consts:
        if isinstance(value, Code):
            yield from walk_codes(value)


def literal_class_attributes(code):
    """Extract straight-line constant class assignments; never import/call code.

    This deliberately rejects calls and control flow instead of interpreting a
    general Python program. Unknown named constants remain descriptive markers.
    """
    operations, arguments = code.code.split(b"\x6a", 1)
    stack, result = [], {}
    offset = 0
    for opcode in operations:
        if offset >= len(arguments):
            raise ValueError("Missing instruction argument")
        arg = arguments[offset]
        offset += 1
        if opcode == 124:                         # LOAD_CONST
            stack.append(code.consts[arg])
        elif opcode == 199:                       # LOAD_NAME
            name = code.names[arg]
            stack.append(result.get(name, {"constant_name": name}))
        elif opcode == 239:                       # STORE_NAME
            result[code.names[arg]] = stack.pop()
        elif opcode in (221, 125, 133):            # BUILD_TUPLE/LIST/SET
            values = stack[-arg:] if arg else []
            if arg:
                del stack[-arg:]
            stack.append(tuple(values) if opcode == 221 else
                         set(values) if opcode == 133 else list(values))
        elif opcode == 245:                       # BUILD_MAP
            values = stack[-2*arg:] if arg else []
            if arg:
                del stack[-2*arg:]
            stack.append(dict(zip(values[::2], values[1::2])))
        elif opcode == 249:                       # BUILD_CONST_KEY_MAP
            keys = stack.pop()
            values = stack[-arg:] if arg else []
            if arg:
                del stack[-arg:]
            stack.append(dict(zip(keys, values)))
        elif opcode == 44:                        # UNARY_NEGATIVE
            value = stack.pop()
            if type(value) not in (int, float):
                raise ValueError("Non-numeric class expression")
            stack.append(-value)
        elif opcode == 19:                        # RETURN_VALUE
            break
        else:
            raise ValueError("Class contains a nonliteral operation: %d" % opcode)
    return result
