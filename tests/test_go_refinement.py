import copy
import unittest
import tomllib
from tools.convert_go_refinement import convert

class GoRefinementTests(unittest.TestCase):
    def data(self):
        src={"templates":[{"vnum":2301,"refineable":True,"refine_info":{
            "result_vnum":2302,"cost":300,"probability":90,
            "materials":[{"vnum":2311,"count":2}]}},
            {"vnum":2302},{"vnum":2311}]}
        native={"item":[{"vnum":2301,"upgrade":2302,"upgrade_set":1},
                        {"vnum":2302},{"vnum":2311}]}
        return src,native
    def test_exact_recipe(self):
        a,b=self.data()
        raw,report=convert(a,b,1008,"destroyed")
        self.assertEqual(tomllib.loads(raw)["set"],[{"set":1,"chance":90,
            "gold":300,"items":[{"item":2311,"count":2}]}])
        self.assertFalse(report["runtime_verified"])
    def test_fail_closed(self):
        for mutation in ("wrong-result","zero-chance","wrong-mode","material-five",
                         "unknown-field","shared-set","missing-material","duplicate"):
            a,b=self.data()
            r=a["templates"][0]["refine_info"]
            if mutation=="wrong-result": b["item"][0]["upgrade"]=2311
            if mutation=="zero-chance": r["probability"]=0
            if mutation=="wrong-mode": r["keep_on_fail"]=True
            if mutation=="material-five": r["materials"]*=5
            if mutation=="unknown-field": r["mystery"]=1
            if mutation=="shared-set": b["item"].append({"vnum":2303,"upgrade":2302,"upgrade_set":1})
            if mutation=="missing-material": r["materials"][0]["vnum"]=999
            if mutation=="duplicate": a["templates"].append({"vnum":2302})
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                convert(a,b,1008,"destroyed")
    def test_exact_downgrade(self):
        a,b=self.data()
        a["templates"].append({"vnum":2300})
        b["item"].append({"vnum":2300,"upgrade":2301,"upgrade_set":2})
        a["templates"][0]["refine_info"]["fail_result_vnum"]=2300
        self.assertEqual(tomllib.loads(convert(a,b,1008,"down")[0])["smith"][0]["on_fail"],"down")
        b["item"].append({"vnum":2200,"upgrade":2301,"upgrade_set":3})
        with self.assertRaises(ValueError): convert(a,b,1008,"down")
