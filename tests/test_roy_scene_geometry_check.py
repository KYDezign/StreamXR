"""Synthetic dimensions only. No editor, model service, or project data."""
import copy
import unittest

from streamxr.roy.scene_geometry_check import inspect_modules


def element(kind="box", *, x=0, y=0, z=0, w=2, d=2, h=2, yaw=0, material="steel"):
    return dict(kind=kind,x=x,y=y,z=z,w=w,d=d,h=h,yaw=yaw,material=material)


class SceneGeometryTest(unittest.TestCase):
    def test_world_rotation_crosses_module_boundary_and_mentions_both_parts(self):
        fixed = [element(x=15),element(y=3)]
        for angle in (90,-90,270):
            issues=inspect_modules({"other":fixed,"wing":[element(w=9,d=1,yaw=angle)]})
            self.assertEqual(len(issues),1)
            self.assertIn("other #2",issues[0])
            self.assertIn("wing #1",issues[0])
            self.assertIn("пересечение",issues[0])
        self.assertEqual(inspect_modules({"other":fixed,"wing":[element(w=9,d=1,yaw=180)]}),[])

    def test_duplicate_after_axis_swap_ignores_material(self):
        issues=inspect_modules({"a":[element(w=5,d=1,yaw=90)],
                                "b":[element(w=1,d=5,material="dark")]})
        self.assertEqual(issues,["b #1 — дубль a #1"])

    def test_standalone_buildings_open_frames_and_edge_contact_are_valid(self):
        parts=[element("frame",w=8,d=8,h=8),element("column",w=1,d=1,h=12),
               element("rack",x=5),element("platform",x=7),element("gantry",x=9),
               element("shed",x=11),element("box",x=13),element("road",x=11,w=15,h=.1),
               element("trees",x=14),element("shed",x=45)]
        self.assertEqual(inspect_modules({"one":parts}),[])

    def test_circle_bounds_do_not_turn_empty_corners_into_collisions(self):
        tank=element("tank",w=6,d=6,h=5)
        other=element("tank",x=4.5,y=4.5,w=6,d=6,h=5)
        corner=element("box",x=-3,y=-3,w=1,d=1)
        self.assertEqual(inspect_modules({"area":[tank,other,corner]}),[])
        self.assertIn("пересечение",inspect_modules({"area":[tank,element("tower",x=1)]})[0])
        # A tall cylindrical shell has the smaller footprint dimension as diameter.
        self.assertEqual(inspect_modules({"area":[element("column",w=8,d=1),element(x=3)]}),[])

    def test_horizontal_vessel_keeps_actual_diameter_and_saddles_clear(self):
        drum=element("barrel",w=9,d=2,h=5,yaw=90)
        self.assertEqual(inspect_modules({"plant":[drum,element(y=1.5,h=1)]}),[])
        self.assertIn("пересечение",inspect_modules({"plant":[drum,element(y=1.5,h=6)]})[0])

    def test_support_path_crosses_modules_regardless_of_order(self):
        parts={"a":[element(z=7,w=4,d=4)],"b":[element("platform",z=3,h=4,w=5,d=5)],
               "c":[element("column",h=3,x=-2),element("column",h=3,x=2)]}
        self.assertEqual(inspect_modules(parts),[])
        del parts["c"]
        issues=inspect_modules(parts)
        self.assertTrue(any("b #1" in s and "нет опоры" in s for s in issues))
        self.assertTrue(any("a #1" in s and "до земли" in s for s in issues))

    def test_upper_deck_and_rack_shelves_support_equipment(self):
        self.assertEqual(inspect_modules({"rack":[element("rack",w=10,d=8,h=10)],
            "loads":[element(z=9.05,x=2),element(z=4.85,x=-2)]}),[])

    def test_sphere_bottom_must_land_on_a_support(self):
        sphere=element("sphere",w=6,d=6,h=6,z=5)
        self.assertEqual(inspect_modules({"s":[sphere,element("column",w=1,d=1,h=5)]}),[])
        for support in [element("frame",w=10,d=10,h=5),element("column",x=2.7,w=.5,d=.5,h=5)]:
            issues=inspect_modules({"s":[sphere,support]})
            self.assertEqual(len(issues),1)
            self.assertIn("s #1",issues[0])
            self.assertIn("опор",issues[0])
        self.assertEqual(inspect_modules({"s":[element("sphere")]}),[])

    def test_isolated_pipe_network_is_one_finding_and_roads_are_not_anchors(self):
        line=[element("pipe",x=x,w=6,d=.5,h=1) for x in (-6,0,6)]
        modules={"section":line,"other":[element("road",w=25),element("shed",x=26)]}
        issues=inspect_modules(modules)
        self.assertEqual(len(issues),1)
        self.assertIn("section #1",issues[0])
        self.assertIn("оторван",issues[0])
        modules["end"]=[element("tank",x=10)]
        self.assertEqual(inspect_modules(modules),[])

    def test_pipe_into_vessel_is_distinct_from_pipe_through_vessel(self):
        wall=element("shed",w=4,d=4,h=6)
        pipe=element("pipe",w=12,d=1,h=3,yaw=90)
        self.assertIn("пересечение",inspect_modules({"a":[pipe],"b":[wall]})[0])
        self.assertEqual(inspect_modules({"a":[dict(pipe,y=-7)],"b":[wall]}),[])
        self.assertEqual(inspect_modules({"a":[dict(pipe,h=8)],"b":[wall,element("rack",y=-5,h=8)]}),[])

    def test_pipe_stands_reach_the_platform_but_not_across_an_air_gap(self):
        tube=element("pipe",z=3,w=8,d=.5,h=4)
        support=element("platform",h=3,w=10,d=5)
        self.assertEqual(inspect_modules({"pipe":[tube],"support":[support]}),[])
        self.assertTrue(inspect_modules({"pipe":[dict(tube,z=5)],"support":[support]}))

    def test_deterministic_limit_no_input_mutation_and_empty_scene(self):
        parts={f"unit-{n}":[element("sphere",x=n*4,z=3)] for n in reversed(range(20))}
        original=copy.deepcopy(parts)
        issues=inspect_modules(parts)
        self.assertEqual(len(issues),12)
        self.assertEqual(issues,inspect_modules(dict(reversed(list(parts.items())))))
        self.assertEqual(original,parts)
        self.assertEqual(inspect_modules({}),[])
        self.assertIn("broken #2",inspect_modules({"broken":[element(),element(yaw=45)]})[0])
