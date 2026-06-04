from tree_sitter import Language
import os

LIB_PATH = "/tmp/cobol.so"

if not os.path.exists(LIB_PATH):
    Language.build_library(
        LIB_PATH,
        ["/opt/tree-sitter-cobol"]
    )

COBOL_LANGUAGE = Language(LIB_PATH, "COBOL")