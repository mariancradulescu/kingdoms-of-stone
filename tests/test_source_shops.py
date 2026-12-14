import tempfile
from pathlib import Path
import tomllib
import unittest
import zipfile

from tools.convert_source_shops import convert, rows, run


def table(name,columns,values):
    q=chr(96)
    return (f"CREATE TABLE {q}{name}{q} (\n"+
        ",\n".join(f"  {q}{c}{q} int" for c in columns)+
        "\n) ENGINE=InnoDB;\n"+
        f"INSERT INTO {q}{name}{q} VALUES\n"+
        ",\n".join("("+",".join(str(v) for v in row)+")" for row in values)+";\n").encode()


def snapshot(extra=False):
    return b"".join([
        table("shop",["vnum","name","npc_vnum"],[(1,"'test, merchant'",9001),(2,"'other'",9002),(3,"'special'",0)]),
        table("shop_item",["shop_vnum","item_vnum","count"],[(1,100,2),(1,101,20),(1,102,5),(2,100,201),(3,100,1)]+([(1,999,1)] if extra else [])),
        table("item_proto",["vnum","size","flag","gold","stack","shop_buy_price"],[(100,1,4,50,200,9999),(101,1,12,4,200,9999),(102,2,12,0,200,9999)]),
        table("mob_proto",["vnum","type"],[(9001,1),(9002,1)]),
    ])


class SourceShopTests(unittest.TestCase):
    def test_exact_base_prices_and_whole_shop_deferral(self):
        result,report=convert(snapshot())
        self.assertEqual(report["candidate_shops"],1)
        self.assertEqual(report["candidate_goods"],3)
        self.assertEqual([g["price"] for g in result[0]["goods"]],[100,5,5])
        self.assertEqual(sum(r["goods"] for r in report["deferred"]),2)
        self.assertFalse(report["native_runtime_verified"])
        self.assertTrue(report["base_prices_only"])
        self.assertEqual(report["deferred"][0]["reasons"],["count_not_representable"])
        self.assertIn("no_direct_npc",report["deferred"][1]["reasons"])
        result,report=convert(snapshot(True))
        self.assertEqual(result,[])
        self.assertEqual(sum(r["goods"] for r in report["deferred"]),6)

    def test_literal_only_and_duplicate_refusal(self):
        raw=snapshot()
        q=bytes([96])
        self.assertEqual(rows(raw,"shop")[0]["name"],b"'test, merchant'")
        with self.assertRaises(ValueError):
            rows(raw.replace(b"(1,100,2)",b"(1,100,NOW())"),"shop_item")
        with self.assertRaises(ValueError):
            convert(raw.replace(b"(2,100,201)",b"(1,100,2)"))
        with self.assertRaises(ValueError):
            rows(raw.replace(b"INSERT INTO "+q+b"shop"+q,b"INSERT IGNORE INTO "+q+b"shop"+q),"shop")

    def test_actual_candidate_toml_serialization_and_source_preservation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.zip"
            with zipfile.ZipFile(source,"w") as z:
                z.writestr("source/dumps/world.sql",snapshot())
            before=source.read_bytes()
            report=run(source,root/"out")
            self.assertEqual(source.read_bytes(),before)
            content=tomllib.loads((root/"out/operator/shops.toml").read_text())
            self.assertEqual(sorted(x.name for x in (root/"out/operator").iterdir()),["shops.toml"])
            self.assertEqual(content["format"],1)
            self.assertEqual(len(content["good"]),3)
            self.assertEqual([g["price"] for g in content["good"]],[100,5,5])
            self.assertEqual(report["candidate_goods"],3)
            with self.assertRaises(FileExistsError):
                run(source,root/"out")
