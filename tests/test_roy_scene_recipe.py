"""Synthetic primitives only. No project, provider or editor required."""
import unittest

from streamxr.roy import scene_plan
from streamxr.roy.scene_recipe import PROMPT, compile_module


ZONE = {"id":"demo"}
ROW = "box blue 1 2 0 2 3 4 0"
BLOCK = "DEF sample\n" + ROW + "\nEND\n"


class SceneRecipe(unittest.TestCase):
    def reject(self, text, line, reason=".+"):
        with self.assertRaisesRegex(ValueError, rf"строка {line}: .*{reason}"):
            compile_module(text, ZONE)

    def test_prompt_is_small_and_its_example_executes_as_data(self):
        self.assertLessEqual(len(PROMPT),1600)
        parts=compile_module(PROMPT.split("\n",1)[1],ZONE)
        self.assertEqual([(i["x"],i["y"]) for i in parts],[(0,-1),(0,1),(4,-1),(4,1)])
        self.assertEqual([i["kind"] for i in parts],["box","sphere"]*2)

    def test_legacy_arrays_use_identical_coordinates_and_keys(self):
        raw="demo box light 2.5 0 0 .1 2 5 -90 2 3 -6 5"
        self.assertEqual(compile_module(raw,ZONE),scene_plan.expand(raw,[ZONE])["demo"])
        self.assertEqual(len(compile_module("demo "+ROW,ZONE)),1)
        self.assertEqual(len(compile_module("demo "+ROW+" 1 2 0 4",ZONE)),2)

    def test_local_center_turn_vertical_offsets_and_placement_axes(self):
        raw=BLOCK+"USE sample 10 5 7 90 2 2 6 8"
        parts=compile_module(raw,ZONE)
        self.assertEqual([(i["x"],i["y"],i["z"]) for i in parts],
                         [(8,6,7),(8,14,7),(14,6,7),(14,14,7)])
        self.assertEqual(parts[0],dict(kind="box",material="blue",x=8,y=6,z=7,
                                       w=2,d=3,h=4,yaw=90))
        parts[0]["material"]="red"
        self.assertTrue(all(i["material"]=="blue" for i in parts[1:]))

    def test_nested_blocks_compose_turns_and_never_mutate_templates(self):
        raw=(BLOCK+"DEF twin\nUSE sample 0 2 1 -90 2 1 5 0\nEND\n"
             "USE twin 0 0 3 90\nUSE sample 0 0 0 180\ndemo "+ROW)
        parts=compile_module(raw,ZONE)
        self.assertEqual([(i["x"],i["y"],i["z"],i["yaw"]) for i in parts],
                         [(-1,2,4,0),(-1,7,4,0),(-1,-2,0,180),(1,2,0,0)])

    def test_limits_apply_before_copying_each_array(self):
        eighty=BLOCK+"USE sample 0 0 0 0 10 8 3 4"
        self.assertEqual(len(compile_module(eighty,ZONE)),80)
        self.reject(eighty+"\ndemo "+ROW,5,"80")
        self.reject(BLOCK+"USE sample 0 0 0 0 9 9 1 1",4,"80")
        self.reject(BLOCK+"DEF many\nUSE sample 0 0 0 0 10 8 1 1\nEND\n"
                    "DEF next\nUSE many 0 0 0 0 2 1 1 0\nEND",8,"80")
        self.reject("\n"*96+"demo "+ROW,97,"96")
        self.reject("x"*8193,1,"8192")
        self.reject("".join(BLOCK.replace("sample",f"n{i}") for i in range(13)),37,"12")

    def test_extents_checked_after_rotation_elevation_and_repetition(self):
        for fields,axis in [("98 -2 0 0 2 1 .1 0","X"),("0 58 0 90 1 2 0 .1","Y"),
                            ("-97 0 0 90","X"),("0 0 136.1 0","Z")]:
            with self.subTest(fields=fields):
                self.reject(BLOCK+"USE sample "+fields,4,axis)
        at_edge=compile_module(BLOCK+"USE sample 98 0 136 0",ZONE)
        self.assertEqual(at_edge[0]["x"],99)

    def test_no_unknown_instruction_file_expression_or_non_finite_literal(self):
        for value in ("nan","Infinity","1/2","4*4","(2+2)","file:shape","../tmp","1e999",
                      "1_2","1,5","1e-9999","361","-361","x"*120):
            with self.subTest(value=value):
                self.reject(BLOCK+f"USE sample {value} 0 0 0",4)
        for row in ("import os","run command","demo USE sample 0 0 0 0 2 1 1 0",
                    "wrong "+ROW,"demo "+ROW+" extra","demo "+ROW.replace("box","code"),
                    "demo "+ROW.replace("blue","path"),"DEF ../name","DEF a b","END",""):
            with self.subTest(row=row):
                self.reject(row,1)
        for zone in (None, {}, {"id": "../demo"}, {"id": 5}):
            with self.assertRaisesRegex(ValueError,"строка 1"):
                compile_module(BLOCK+"USE sample 0 0 0 0",zone)

    def test_syntax_errors_identify_the_actual_line(self):
        self.reject("DEF q\n\nEND",3,"пустое")
        self.reject(BLOCK+"DEF sample",4,"занято")
        self.reject(BLOCK+"DEF open\n"+ROW,4,"END")
        self.reject("DEF outer\nDEF inner",2,"END")
        self.reject("DEF x\nUSE x 0 0 0 0\nEND",2,"завершённого")
        self.reject("USE future 0 0 0 0\nDEF future\n"+ROW+"\nEND",1)
        self.reject(BLOCK,3,"размещённых")
        self.reject(BLOCK+"USE sample 0 0 0 45",4,"yaw")
        self.reject("DEF sample\nbox blue 0 0 0 .01 1 1 0\nEND",2,"0.1")
        for spec in ("1 2 0 0","2 1 0 1","0 1 1 0","1 11 0 1","2.1 1 1 1","1 2 0"):
            with self.subTest(spec=spec):
                self.reject(BLOCK+"USE sample 0 0 0 0 "+spec,4)
