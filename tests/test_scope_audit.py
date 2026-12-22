from unittest import TestCase
from unittest.mock import patch
from rdflib import Literal,Namespace,RDF
import os
from tools import scope_audit as audit

s=Namespace("urn:streamxr:")


def fixture():
    return audit.graph({'commit':'a'*40, 'sha256':'b'*64,'matches':{}},
                       {'example.txt':b'neutral'},
                       {'ue_tree':('unreal',False,'unreal.read')})


class ScopeGateTests(TestCase):
    def test_clean_and_bad_tool(self):
        g=fixture()
        self.assertTrue(audit.conforms(g))
        item=next(g.subjects(RDF.type,s.ToolArtifact))
        g.set((item,s.neutral,Literal(False)))
        self.assertFalse(audit.conforms(g))

    def test_project_must_have_one_matching_key_and_be_outside_tool(self):
        g=fixture()
        g.add((s.overlay,RDF.type,s.ProjectKnowledge))
        self.assertFalse(audit.conforms(g))
        g.add((s.overlay,s.projectScoped,Literal('a'*64)))
        g.add((s.overlay,s.hasProjectKey,Literal('a'*64)))
        g.add((s.overlay,s.inToolRepo,Literal(False)))
        self.assertTrue(audit.conforms(g))
        g.set((s.overlay,s.hasProjectKey,Literal('b'*64)))
        self.assertFalse(audit.conforms(g))
        g.set((s.overlay,s.hasProjectKey,Literal('a'*64)))
        g.set((s.overlay,s.inToolRepo,Literal(True)))
        self.assertFalse(audit.conforms(g))

    def test_mutation_in_role_path_or_seed_rejects_build(self):
        with patch.dict(os.environ,STREAMXR_SCOPE_TERMS='["examplePartner"]'):
            for path,body in [('agents/x.md',b'ExamplePartner'),('skills/ExamplePartner/doc.md',b'x'),
                              ('frontend/src-tauri/src/knowledge_seed.tool.json',b'{"project":"ExamplePartner"}')]:
                with patch.object(audit,'files',return_value=[(path,body)]),patch.object(audit,'git',return_value=b'a'*40):
                    report,data=audit.measure()
                self.assertIn(path,report['matches'])
                self.assertFalse(audit.conforms(audit.graph(report,data,{})))

    def test_two_owners_denied(self):
        g=fixture()
        g.add((s.duplicate,RDF.type,s.Bridge))
        g.add((s.ue_tree,s.ownedBy,s.duplicate))
        self.assertFalse(audit.conforms(g))

    def test_missing_revision_or_permission_denied(self):
        for triple in [(s.Checked,s.digest,None),(s.ue_tree,s.requires,None),(s.ue_tree,s.schema,None)]:
            g=fixture()
            g.remove(triple)
            self.assertFalse(audit.conforms(g))

    def test_commands_not_exposed_in_editor_stay_denied(self):
        commands=audit.contracts()
        self.assertEqual(len(commands),61)
        for command in ('blender_clear','blender_tool_add'):
            self.assertEqual(commands[command],('blender',True,'deny'))
