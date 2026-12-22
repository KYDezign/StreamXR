"""Compiler-only tests. No imported model code, editor, files or provider."""
import ast
from textwrap import indent
from unittest import TestCase

from streamxr.roy import workshop_code as compiler


def layout(body):
    return "def layout():\n" + indent(body, "    ") + "\n"


class WorkshopCode(TestCase):
    def test_show_which_repetition_crosses_the_boundary_without_exposing_source(self):
        src=layout("for i in range(3):\n    box((158+i,0,1),(2,2,2),'blue')")
        with self.assertRaises(compiler.EnvelopeError) as error:
            compiler.compile_module(src)
        self.assertIn("строка 3, вызов 3",error.exception.detail)
        self.assertIn("X от 159 до 161",error.exception.detail)
        self.assertIn("box",error.exception.detail)
        self.assertNotIn("blue",error.exception.detail)
        self.assertNotIn("строка",str(error.exception))

    def test_marker_identifies_primitive_but_never_copies_model_defined_names(self):
        for body,allowed in (("rack('Private',0,0,20,19,2,'X')","rack"), ("Private()","")):
            with self.assertRaises(ValueError) as error:
                compiler.compile_module(layout(body))
            self.assertIn("строка 2",error.exception.detail)
            self.assertIn(allowed,error.exception.detail)
            self.assertNotIn("Private",error.exception.detail)

    def test_structure_ignores_style_offset_scale_and_call_order(self):
        def fp(body):
            return compiler.structure(compiler.compile_module(layout(body)))
        first = "group('One')\nbox((1,2,1),(4,2,2),'blue')\ncyl((7,3,0),(7,3,4),.3,'steel')"
        changed = "group('Two')\ncyl((24,-4,8),(24,-4,0),.6,'white')\nbox((12,-6,2),(8,4,4),'red')"
        original = fp(first)
        self.assertRegex(original,r"^[0-9a-f]{64}$")
        self.assertEqual(original,fp(changed))
        for variant in (first.replace("(7,3","(6,3"), first.replace("4,2,2","4,3,2"),
                        first.replace("1,2,1","1,2,2"), first.replace(".3,",".4,"),
                        first+"\nbox((1,2,1),(4,2,2),'blue')"):
            self.assertNotEqual(original,fp(variant))

    def test_structure_preserves_relative_positions_across_module_boundaries(self):
        left = "tower('A',1,5,30,4,'atmos')"
        right = "frame('B',15,5,10,6,2)"
        model = compiler.model_structure
        signature = model({"left":layout(left),"right":layout(right)})
        self.assertEqual(signature,model({"together":layout(right+"\n"+left)}))
        self.assertEqual(signature,model({"b":layout(right),"a":layout(left)}))
        self.assertEqual(signature,model({"a":layout(left.replace("1,5","-4,9")),
                                           "b":layout(right.replace("15,5","10,9"))}))
        swapped = {"a":layout(left.replace("1,5","15,5")),"b":layout(right.replace("15,5","1,5"))}
        self.assertNotEqual(signature,model(swapped))
        for modified in (right.replace("15,5","16,5"),right.replace(",2)",",3)")):
            self.assertNotEqual(signature,model({"a":layout(left),"b":layout(modified)}))
        for invalid in ({},None,{"a":"layout()"},{"a":layout(left),"b":"pass"},
                        {str(i):layout(left) for i in range(33)}):
            with self.assertRaises(ValueError):
                model(invalid)

    def test_structure_keeps_discrete_arguments_and_ignores_variable_names(self):
        def fp(body):
            return compiler.structure(layout(body))
        for before,after in [("pumps('A',0,0,2)","pumps('A',0,0,3)"),
                             ("rack('A',0,0,24,3,1)","rack('A',0,0,24,3,1,'Y')"),
                             ("tower('A',0,0,35,3,'reform')","tower('A',0,0,35,3,'reactor')")]:
            self.assertNotEqual(fp(before),fp(after))
        self.assertEqual(fp("for i in range(2):\n    box((i*3,1,1),(1,1,1),'blue')"),
                         fp("box((5,2,1),(1,1,1),'red')\nbox((8,2,1),(1,1,1),'steel')"))

    def reject(self, *bodies):
        for body in bodies:
            with self.subTest(body=body[:90]), self.assertRaises(ValueError):
                compiler.compile_module(layout(body))

    def test_expansion_is_canonical_and_literal_only(self):
        raw = layout("""group("S1")
light = 'silver'
for k in range(3,-1,-2):
    x = k*2-4
    for j in range(2):
        a = [x, j, 0]
        cyl(a, end=(x, j, (8+k%2)//2), radius=1/10, mat=light)
""")
        result = compiler.compile_module(raw)
        expected = ["group('S1')"]
        expected += [f"cyl(({x}, {j}, 0), ({x}, {j}, 4), 0.1, 'silver', 16)"
                     for x in (2,-2) for j in (0,1)]
        self.assertEqual(result,layout("\n".join(expected)))
        self.assertEqual(compiler.compile_module(result),result)

    def test_all_public_signatures_default_arguments_and_palette(self):
        calls = [
            "group('A_1')", "box((0,0,1),(1,2,2),'steel')",
            "cyl((1,1,0),(1,1,2),.2,'pipe_silver')", "ball((0,0,2),(1,2,1),'glass')",
            "beam((0,0,0),(0,0,3),.2,.3,'blue')",
            "pipe([(0,0,2),(3,0,2),(3,4,2)],.2,'insul',n=16)",
            "ring((1,2,3),1,.2,'silver')", "tower('B',0,0,35,3,'vacuum')",
            "rack('C',0,0,40,4,2)", "frame('D',0,0,20,10,2)",
            "aircool('E',0,0,5,12,3)", "heater('F',0,0)",
            "pumps('G',0,0,2)", "vessels('H',0,0,2)",
        ]
        result = compiler.compile_module(layout("\n".join(calls)))
        self.assertIn("0.2, 'insul', 0.5, 16)",result)
        self.assertIn("40, 4, 2, 'X')",result)
        self.assertEqual(compiler.compile_module(result),result)
        tree = ast.parse(result)
        self.assertEqual(len(tree.body[0].body),len(calls))
        for row in tree.body[0].body:
            self.assertIsInstance(row,ast.Expr)
            self.assertIsInstance(row.value.func,ast.Name)
            self.assertIn(row.value.func.id+"(",compiler.API_GUIDE)
            self.assertFalse(row.value.keywords)
            for arg in row.value.args:
                self.assertTrue(all(isinstance(node,(ast.Constant,ast.Tuple,ast.Load,ast.UnaryOp,ast.USub))
                                    for node in ast.walk(arg)))
        self.assertEqual(len(set(compiler.MATERIALS)),24)
        for mat in compiler.MATERIALS:
            self.assertIn(mat,compiler.API_GUIDE)
            compiler.compile_module(layout(f"box((0,0,2),(2,2,2),'{mat}')"))

    def test_module_boundary(self):
        good = layout("heater('A',1,2)")
        for source in (None, b"", "", "pass", good+good, good+"layout()", "import bpy\n"+good,
                       "@decorate\n"+good, "async "+good, good.replace("layout","other"),
                       good.replace("()","(x=1)"), good.replace("()","(*args)"),
                       good.replace("()","(**kw)"), good.replace("()", "() -> int"),
                       good+"\x00", good+"\ud800", good+"#"+("x"*48000)):
            with self.subTest(source=str(source)[:60]), self.assertRaises(ValueError):
                compiler.compile_module(source)
        self.reject("group('Only')","v=1","pass","def inner(): pass","return 1")

    def test_no_execution_or_language_escape(self):
        self.reject("import os","from math import sin","global a","while 1: pass","layout()",
                    "flush({})","look()","_emit(1)","bpy.ops.object.delete()",
                    "x = (0).__class__","a = __import__('os')","box = 1","range = 2",
                    "x = [i for i in range(2)]","a = lambda: 1","x = getattr(obj,'name')",
                    "group(f'{1}')","group('A\\npass')","group('x;run')","group('../outside')",
                    "group('__builtins__')","group('')","group('1A')","group(123)",
                    "group('A'*10000)","group(name='A', **kw)","heater(*args)",
                    "for i in range(0):\n    bad()", "for i in range(2):\n    bad()",
                    "heater('A',0,0)\nif False: pass", "x = a[0]", "x = y = 1",
                    "heater('A',0,0)\n__import__('unused')")

    def test_binding_and_value_types(self):
        self.reject("heater('A',1)", "heater('A',1,2,3)", "heater('A',x=1,x=2)",
                    "heater('A',0,x=1)", "heater('A',0,z=2)", "heater('A',missing,0)",
                    "heater('A',False,0)", "heater('A',1e999,0)", "heater('A',2j,0)",
                    "heater('A',1/0,0)", "heater('A',3%0,0)", "heater('A',1//0,0)",
                    "heater('A',1e5*2-2e5,0)", "heater('A',2**99999,0)",
                    "heater('A',1<<100,0)", "heater('A', (1,)*10000, 0)",
                    "heater('A', 'x' % 1, 0)", "heater('A', (1,2), 0)",
                    "box((0,0,1),(1,1,1),'unknown')", "box((0,0,1),(1,1,1),('steel',))")

    def test_degenerate_geometry_and_bounds(self):
        self.reject("box((0,0),(1,1,1),'steel')","box((0,0,2),(1,0,1),'steel')",
                    "box((0,0,1),(1,1,3),'steel')", "box((160,0,2),(1,1,1),'steel')",
                    "ball((0,0,1),1,'blue')", "ball((0,0,1),(1,-1,1),'blue')",
                    "ring((0,0,0),1,.1,'steel')","ring((0,0,2),.1,.1,'steel')",
                    "ring((0,0,2),1,.1,'steel',5)","ring((0,0,2),1,.1,'steel',8.0)",
                    "cyl((1,1,1),(1,1,1),1,'steel')","cyl((0,0,0),(1,0,0),.5,'steel')",
                    "cyl((0,0,1),(1,0,1),0,'steel')","cyl((0,0,1),(1,0,1),.2,'steel',65)",
                    "beam((0,0,1),(0,0,1),.1,.2,'blue')","beam((0,0,1),(1,1,1),.1,0,'blue')",
                    "pipe([(0,0,2)],.1,'blue')","pipe([(0,0,2),(0,0,2)],.1,'blue')",
                    "pipe([(0,0,2),(0,1,2),(0,0,2)],.1,'blue')",
                    "pipe([(0,0,2),(0,1,2)],.1,'blue',bend=-1)")

    def test_composite_limits(self):
        self.reject("tower('A',0,0,30,3,'unknown')","tower('A',0,0,30,0,'atmos')",
                    "tower('A',0,0,140,3,'reactor')","heater('A',154,0)",
                    "rack('B',0,0,16,2,1,'Z')","rack('B',0,80,100,2,1,'Y')",
                    "rack('B',0,0,16,2,1.0)","frame('C',0,0,6.25,8,2)",
                    "frame('C',0,0,10,8,0)","aircool('D',0,0,8,3,5)",
                    "aircool('D',0,0,0,12,2)","pumps('E',0,0,0)","vessels('F',0,0,17)")
        compiler.compile_module(layout("rack('B',0,80,100,2,1,'X')"))

    def test_complexity_limits_include_expanded_work(self):
        self.reject("for i in range(65):\n    heater('A',0,0)",
                    "for i in range(1,4,0):\n    heater('A',0,0)",
                    "for i in range(64):\n    for j in range(64):\n        for k in range(64):\n            x = k\nheater('A',0,0)",
                    "for i in range(64):\n    for j in range(9):\n        box((i,j,1),(1,1,1),'steel')",
                    "for i in range(32):\n    tower('A',i,0,40,4,'reactor')",
                    "for i in range(64):\n    frame('A',i,0,24,8,3)",
                    "a=(1,2,3)\n"+"a=(a,a,a)\n"*70+"heater('A',0,0)",
                    "x="+"1+"*1000+"2\nheater('A',0,0)",
                    "x="+"("*36+"1"+")"*36+"\nheater('A',0,0)",
                    "\n".join(f"group('A{i}')" for i in range(65))+"\nheater('A',0,0)")
