"""Escritor mínimo de Collada (.dae) para o BeamNG (Z-up, unidades em metros)."""
from __future__ import annotations

import math
from collections import defaultdict

Vec3 = tuple[float, float, float]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(a: Vec3) -> Vec3:
    ln = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    if ln < 1e-9:
        return (0.0, 0.0, 1.0)
    return (a[0] / ln, a[1] / ln, a[2] / ln)


def _f(v: float) -> str:
    s = f"{v:.3f}"
    return "0.000" if s == "-0.000" else s


class MeshBuilder:
    """Acumula triângulos agrupados por material."""

    def __init__(self) -> None:
        self.tris: dict[str, list[tuple[Vec3, Vec3, Vec3]]] = defaultdict(list)

    def tri(self, mat: str, a: Vec3, b: Vec3, c: Vec3) -> None:
        self.tris[mat].append((a, b, c))

    def quad(self, mat: str, a: Vec3, b: Vec3, c: Vec3, d: Vec3) -> None:
        """Quad em ordem anti-horária vista de fora."""
        self.tri(mat, a, b, c)
        self.tri(mat, a, c, d)

    # ----------------------------------------------------------------
    def to_dae(self, name: str) -> str:
        positions: list[Vec3] = []
        normals: list[Vec3] = []
        groups: dict[str, list[int]] = {}

        for mat, tris in self.tris.items():
            idx: list[int] = []
            for a, b, c in tris:
                n = _norm(_cross(_sub(b, a), _sub(c, a)))
                for v in (a, b, c):
                    idx.append(len(positions))
                    positions.append(v)
                    normals.append(n)
            groups[mat] = idx

        pos_txt = " ".join(_f(c) for v in positions for c in v)
        nrm_txt = " ".join(_f(c) for v in normals for c in v)

        mats_xml = []
        for mat in groups:
            mats_xml.append(
                f'    <material id="{mat}" name="{mat}">\n'
                f'      <instance_effect url="#fx_{mat}"/>\n'
                f'    </material>')
        fx_xml = []
        for mat in groups:
            fx_xml.append(
                f'    <effect id="fx_{mat}">\n'
                f'      <profile_COMMON>\n'
                f'        <technique sid="common">\n'
                f'          <lambert>\n'
                f'            <diffuse><color>1 1 1 1</color></diffuse>\n'
                f'          </lambert>\n'
                f'        </technique>\n'
                f'      </profile_COMMON>\n'
                f'    </effect>')

        tri_xml = []
        for mat, idx in groups.items():
            p_txt = " ".join(f"{i} {i}" for i in idx)
            tri_xml.append(
                f'      <triangles material="{mat}" count="{len(idx) // 3}">\n'
                f'        <input semantic="VERTEX" source="#{name}-verts" offset="0"/>\n'
                f'        <input semantic="NORMAL" source="#{name}-normals" offset="1"/>\n'
                f'        <p>{p_txt}</p>\n'
                f'      </triangles>')

        bind_xml = "\n".join(
            f'            <instance_material symbol="{mat}" target="#{mat}"/>'
            for mat in groups)

        return f"""<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset>
    <contributor><authoring_tool>alvorada-generator</authoring_tool></contributor>
    <unit meter="1.0" name="meter"/>
    <up_axis>Z_UP</up_axis>
  </asset>
  <library_materials>
{chr(10).join(mats_xml)}
  </library_materials>
  <library_effects>
{chr(10).join(fx_xml)}
  </library_effects>
  <library_geometries>
    <geometry id="{name}-geom" name="{name}">
      <mesh>
        <source id="{name}-positions">
          <float_array id="{name}-positions-array" count="{len(positions) * 3}">{pos_txt}</float_array>
          <technique_common>
            <accessor source="#{name}-positions-array" count="{len(positions)}" stride="3">
              <param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>
            </accessor>
          </technique_common>
        </source>
        <source id="{name}-normals">
          <float_array id="{name}-normals-array" count="{len(normals) * 3}">{nrm_txt}</float_array>
          <technique_common>
            <accessor source="#{name}-normals-array" count="{len(normals)}" stride="3">
              <param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>
            </accessor>
          </technique_common>
        </source>
        <vertices id="{name}-verts">
          <input semantic="POSITION" source="#{name}-positions"/>
        </vertices>
{chr(10).join(tri_xml)}
      </mesh>
    </geometry>
  </library_geometries>
  <library_visual_scenes>
    <visual_scene id="scene" name="scene">
      <node id="{name}" name="{name}" type="NODE">
        <instance_geometry url="#{name}-geom">
          <bind_material>
            <technique_common>
{bind_xml}
            </technique_common>
          </bind_material>
        </instance_geometry>
      </node>
    </visual_scene>
  </library_visual_scenes>
  <scene><instance_visual_scene url="#scene"/></scene>
</COLLADA>
"""
