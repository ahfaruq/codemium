#!/usr/bin/env python3
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from parsers import parse_source, parser_runtime, _symbol_id

CASES={
 "go":("sample.go",'package demo\nimport "fmt"\nfunc helper() {}\nfunc outer() { helper(); fmt.Println("x") }\n'),
 "rust":("sample.rs","use std::io;\nfn helper() {}\nfn outer() { helper(); }\n"),
 "java":("Sample.java","import java.util.List; class Sample { void helper() {} void outer() { helper(); } }"),
 "php":("sample.php","<?php use App\\Service; function helper() {} function outer() { helper(); }"),
 "csharp":("Sample.cs","using System; class Sample { void helper() {} void outer() { helper(); } }"),
}
for language,(path,source) in CASES.items():
    result=parse_source(path,language,source)
    assert result.parser=="tree-sitter-"+language,(language,result.parser,result.metadata)
    symbols={s["name"]:s for s in result.facts["symbols"]}
    assert {"helper","outer"} <= symbols.keys(),(language,symbols)
    outer=symbols["outer"]
    assert any(c["source"]==_symbol_id(path,outer["qualified_name"],outer["kind"])
               and c["target_name"]=="helper" for c in result.facts["calls"]),(language,result.facts)
    assert result.facts["imports"],(language,result.facts)
    assert language in parser_runtime()["deep_languages"]
    assert not result.metadata["semantic_resolution"]
print("PASS: five extended syntax-backed languages")
