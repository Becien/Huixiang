"""The same local Blender commit path is used by the UI and these MCP tools."""
from typing import Any,Literal
from mcp.server.fastmcp import Image
from .session import Portrait
from .schema import catalog
def install(server,session):
    portrait=Portrait(session)
    @server.tool()
    def huixiang_catalog()->dict:
        """All active native specs (71 on Human89) with native units and all normalized face fields. Chinese labels, section and positive directions. Valid range [-1,1]."""
        from .design_review import catalog as styles
        from .rim_design import catalog as quad_catalog
        from .lower_core import catalog as detail_catalog
        return dict(nativeControls=portrait.refs,lowerFace=detail_catalog(),controls=catalog(),rim4=quad_catalog(),presets=styles(),min=-1,max=1,neutral=0,axis_notes='正值沿说明方向。以下为 Base 的单轴参考范围，组合需要重新校验。',suggested={'eye.growth':[-.50,.50],'lid.lowerHeight':[-.75,1],'rim.lower.25.depth':[-1,.75],'curve.lower.88.z':[-1,.50],'corner.outer.y':[-.75,1]})
    @server.tool()
    def huixiang_body_profile(stamp:str)->dict:
        """Measure front/side silhouette at the latest committed T-pose. Compares bust, waist and hip spans without modifying slider values. Not clothing or circumference."""
        from .profile_measure import inspect
        return inspect(portrait,stamp)
    @server.tool()
    def huixiang_state(include_mesh:bool=False)->dict:
        """Get current stage stamp, recipe, geometry health, active native values and available user names. Optional real parts in world millimeters."""
        return portrait.status(mesh=include_mesh)
    @server.tool()
    def huixiang_start(source:Literal['Base']='Base',native:dict[str,Any]|None=None)->dict:
        """Create a clean portrait from a native source. Native changes are optional."""
        return portrait.start(source,native)
    @server.tool()
    def huixiang_draft(stamp:str,values:dict[str,Any],replace:bool=False)->dict:
        """Predict unclamped skin before safety relaxation and accessory follow. Sparse edits by default. Does not commit."""
        return portrait.draft(stamp,values,replace)
    @server.tool()
    def huixiang_apply(stamp:str,values:dict[str,Any],replace:bool=False,native:dict[str,Any]|None=None)->dict:
        """Commit face fields and optional native body changes. Sparse values by default, 0 clears one field. Returns a new stamp only after Blender verification and reopen."""
        return portrait.apply(stamp,values,replace,native)
    @server.tool()
    def huixiang_preview(stamp:str,yaw:float=0,size:int=640,clay:bool=False,parts:bool=True,before:bool=False,trial:bool=False,socket:bool=False,frame:Literal['face','full','half','torso','hands','feet','wrist','elbow','knee']='face')->Image:
        """Render the current approved geometry in Blender. Face and full accept arbitrary yaw in degrees. Detail crops use 0, 40 or 90 degrees only, without trial or socket. Typical angles are 0, ±35, ±60, ±90. Size 128..2048. Before shows the source. Optional trial=true temporarily swaps in unrigged eye and brow guides fitted to the actual sockets. Guide settings persist in the portrait. Guide meshes stay out of the base body. Save separate lash geometry with huixiang_lash_source. Use parts=true, clay=false for trial. Use socket=true by itself to display the actual bare aperture without eye accessories."""
        return Image(path=str(portrait.render(stamp,yaw,size,clay,parts,before,trial,socket,frame)))
    @server.tool()
    def huixiang_lash_source(stamp:str)->dict:
        """Make a separate editable Lashes.blend and a verified receipt for the committed lashGuide. Studio cuts include editable strips, separate tapered blades, local UVs, sculpt keys and a linked blink test. Classic cuts remain quads. Both use exact face space and removable references, without armature binding. Choose a style with huixiang_rim and commit first. Never changes the character or its current stamp."""
        return portrait.lash_source(stamp)
    @server.tool()
    def huixiang_save(stamp:str,name:str)->dict:
        """Store the committed parameter-only recipe under a new name, preserving existing files."""
        return portrait.save(stamp,name)
    @server.tool()
    def huixiang_load(name:str)->dict:
        """Load an existing user listed in huixiang_state and rebuild it."""
        return portrait.load(name)
    @server.tool()
    def huixiang_blend(stamp:str,amount:float,name:str|None=None,recipe:dict[str,Any]|None=None)->dict:
        """Blend facial shape from one name or recipe onto the current body. Amount 0..1. Preserve body coordinates, head sizing, iris and colors, and reject incompatible combinations atomically."""
        from .mix import blend
        return blend(portrait,stamp,amount,name=name,recipe=recipe)
    @server.tool()
    def huixiang_import(recipe:dict[str,Any])->dict:
        """Validate and reproduce a complete Portrait.hx.json document. No custom meshes or file paths."""
        return portrait.import_recipe(recipe)
    @server.tool()
    def huixiang_finish(stamp:str,mode:Literal['auto','flat','restore']='auto',commit:bool=False)->dict:
        """Final fitting after sculpt, before character accessories. Auto raises volume, depth and shade only by 20% once, rounds and clamps. Lateral width, bone-pose positions and localized length remain exact. Zero-volume bodies are preserved. Use flat for intentionally flat designs. Preview first. Commit returns the new stamp and exact recipe. Restore reverses an untouched adjustment."""
        from .finish import finish
        return finish(portrait,stamp,mode,commit)
    @server.tool()
    def huixiang_export(stamp:str,purpose:Literal['auto','exact','character','flat']='auto',name:str|None=None)->dict:
        """Auto finalizes new edits once (+20% on chest controls), preserving unedited shared Base or imported files. Character forces the one-time fitting for an existing unmarked design. Use flat for intentionally flat characters, exact for unchanged scene export. Supply name for a named 89-bone base authoring folder, with editable .blend, fitted Field/Lite meshes in BodyLOD.blend, base FBX, recipe and receipt. Finished clothing, hair and expression attachments are added later by the character workflow."""
        from .finish import export
        return export(portrait,stamp,purpose,name)
    @server.tool()
    def huixiang_face_review(stamp:str)->dict:
        """Compare the actual neutral and applied face in millimetres. Returns both eye contours, per-edge turns, nose/lip/chin landmarks, draft targets and the one-time fitting plan. No modification. Does not grade beauty or private expressions."""
        from .design_review import review
        return review(portrait,stamp)
    @server.tool()
    def huixiang_style(stamp:str,style:Literal['almond','lifted','down','level','wide','balanced','soft','defined'],amount:float=1.,commit:bool=False)->dict:
        """Draft five eye contours or three face profiles. Interpolate from the committed state. Unrelated controls are kept. Preview returns native coordinates, projected section measurements and explicit sliders. Set commit=true to run the normal Blender constraints and cold read."""
        from .design_review import prepare
        return prepare(portrait,stamp,style,amount,commit)
    @server.tool()
    def huixiang_rim(stamp:str,side:Literal['both','left','right']='both',
                      edges:dict[str,Any]|None=None,form:float|None=None,target:dict[str,Any]|None=None,
                      preset:Literal['classic','sharp','soft','lash']|None=None,lashes:dict[str,Any]|None=None,
                      reset_lashes:bool=False,commit:bool=False)->dict:
        """Fit the actual four-edge eye aperture. Left and right refer to the front image. edges is a partial dictionary of top, inner, bottom, outer, each with optional length, curve, angle (-1..1). Preset and form affect both eyes, named edges only affect the indicated side. For an optional metric match on one edge, target accepts edge and one or more of length_mm (projected chord), bow_mm (peak signed height), angle_deg (outward chord angle). Resolved after normalized edits, before mesh checks. Opposite sides use mirrored axes. Actual post-check measurements are returned. Optional lashes: style from catalog.rim4.lashes.styles and weight, length, angle, fan, lower (-1..1). Style selection alone preserves the socket. Only preset='lash' explicitly replaces both four-edge fields with a matching example. For a studio style, use lashes.edit with a partial per-eye dictionary from catalog.rim4.lashes.studio.profiles, applied to side. An explicit eyes map instead replaces both per-eye snapshots. A tufts list replaces that eye's blades. Screen sides; distances in aperture widths. These guide parameters persist with the portrait. Use trial=true in huixiang_preview for the removable 3D guide. Preview never changes state. Commit performs a full native check."""
        from .rim_design import design
        return design(portrait,stamp,side=side,edges=edges,form=form,target=target,preset=preset,lashes=lashes,reset_lashes=reset_lashes,commit=commit)
    @server.tool()
    def huixiang_lower_face(stamp:str,values:dict[str,Any]|None=None,width_mm:float|None=None,
                             replace:bool=False,commit:bool=False,include_mesh:bool=False)->dict:
        """Sculpt lower face on the last ordinary portrait. Independent stamp, arbitrary existing anchor. Keeps all eye rims, eye meshes, brows, lashes, ears, collar and body exactly fixed. Input keys in huixiang_catalog.lowerFace are -1..1. Optional width_mm requests exact lip span instead of lipWidth. Draft first. commit=true checks the whole layer against one anchor, never accumulates drift. Empty values with replace=true reset this layer. Save with huixiang_save. On a layered portrait reset this layer before other base changes."""
        from .lower_service import edit
        return edit(portrait,stamp,values,width_mm=width_mm,replace=replace,commit=commit,mesh=include_mesh)
    return portrait
