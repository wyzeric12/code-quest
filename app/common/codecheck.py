"""정적 검사와 정규화: 접수 Lambda와 채점 Lambda가 같은 규칙을 쓰도록 공통 모듈로 둔다."""
import ast
import hashlib

MAX_LEN = 2000
# string은 뺐다(A1): string.Formatter().get_field("0.__self__.open", …)는 밑줄 이름을 문자열 안에 숨겨 AST 검사를 지난다.
# 문제은행(data/·build/)에 string을 쓰는 문제는 없다 (2026-12-06 확인).
ALLOWED_IMPORTS = {"math", "itertools", "collections", "functools", "re", "heapq", "bisect"}
FORBIDDEN_NAMES = {"eval", "exec", "open", "__import__", "getattr", "setattr", "delattr",
                   "compile", "globals", "locals", "vars", "input", "breakpoint", "help"}
# 밑줄로 시작하지 않지만 실행 중인 프레임(= 실행기 지역 변수)에 닿는 속성 (A1)
FORBIDDEN_ATTRS = {"gi_frame", "gi_code", "cr_frame", "cr_code", "ag_frame", "ag_code",
                   "f_back", "f_locals", "f_globals", "f_builtins", "f_code", "tb_frame", "tb_next"}


class CodeRejected(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def static_check(src: str) -> ast.Module:
    """실행하지 않고 확인할 수 있는 것만 본다. 통과하면 AST를 돌려준다."""
    if len(src) > MAX_LEN:
        raise CodeRejected("CODE_TOO_LONG", f"{len(src)}자")
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        raise CodeRejected("SYNTAX_ERROR", f"{e.lineno}행: {e.msg}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise CodeRejected("FORBIDDEN_IMPORT", a.name)
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS or node.level:
                raise CodeRejected("FORBIDDEN_IMPORT", node.module or ".")
        elif isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or node.id.startswith("__")):
            # __builtins__, __loader__ 등 dunder 이름: __builtins__.eval(...)로 금지 이름·모듈 검사를 통째로 우회할 수 있다
            raise CodeRejected("FORBIDDEN_NAME", node.id)
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in FORBIDDEN_ATTRS):
            # 밑줄로 시작하는 속성 전부: collections._sys._getframe(...)로 실행기 변수(숨김 입력 포함)를 읽을 수 있다
            # 프레임 속성(gen.gi_frame.f_back.f_locals …)도 같은 곳에 닿는다. 정적 검사는 1차 거름이고 실제 방어는 실행 층
            raise CodeRejected("FORBIDDEN_NAME", node.attr)
    return tree


def find_function(tree: ast.Module, name: str, arity: int) -> bool:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            a = node.args
            n = len(a.posonlyargs) + len(a.args)
            return n == arity or (a.vararg is not None and n <= arity)
    return False


class _Rename(ast.NodeTransformer):
    """지역 변수·인자 이름을 나타나는 순서대로 v0, v1 …로 바꾼다. 함수 이름·내장 함수는 그대로."""
    def __init__(self, local_names):
        self.map = {}
        self.local = local_names

    def _n(self, name):
        if name not in self.local:
            return name
        return self.map.setdefault(name, f"v{len(self.map)}")

    def visit_arg(self, node):
        node.arg = self._n(node.arg)
        return node

    def visit_Name(self, node):
        node.id = self._n(node.id)
        return node


def canonical(src_or_tree) -> ast.Module:
    """주석·공백·독스트링·지역 변수 이름 차이를 없앤 AST."""
    import copy
    tree = ast.parse(src_or_tree) if isinstance(src_or_tree, str) else copy.deepcopy(src_or_tree)
    local = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            local.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            local.add(node.id)
    for node in ast.walk(tree):  # 독스트링 제거
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) and isinstance(node.body[0].value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return _Rename(local).visit(tree)


def normalized_hash(src_or_tree) -> str:
    """정규화한 AST의 지문. 모양만 다른 같은 코드는 같은 값이 된다."""
    tree = canonical(src_or_tree)
    dumped = ast.dump(tree, annotate_fields=False, include_attributes=False)
    return hashlib.sha256(dumped.encode()).hexdigest()
