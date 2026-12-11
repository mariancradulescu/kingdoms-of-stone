// Parse material metadata from an actual GR2 test file, then use the existing
// exporter. No material objects are injected into the parsed root in this probe.
using Knit;
using Knit.glTF;

using var input=File.OpenRead(args[0]);
using var reader=new Granny2File(input);
var root=reader.LoadRoot() ?? throw new InvalidDataException("missing root");
if(root.Materials.Count!=3 || root.Textures.Count!=2)
    throw new InvalidDataException("binary material/texture tables not decoded");
var mesh=root.Models.Single().MeshBindings.Single().Mesh!;
if(mesh.MaterialBindings.Count!=2 || mesh.PrimaryTopology!.Groups.Count!=2)
    throw new InvalidDataException("binary material bindings/groups not decoded");
if(!ReferenceEquals(mesh.MaterialBindings[0].Material,root.Materials[0]) ||
   !ReferenceEquals(mesh.MaterialBindings[1].Material,root.Materials[1]) ||
   ReferenceEquals(root.Materials[0],root.Materials[1]) ||
   !ReferenceEquals(root.Materials[0].Texture,root.Textures[0]) ||
   !ReferenceEquals(root.Materials[2].Texture,root.Textures[1]) ||
   !ReferenceEquals(root.Materials[1].Maps.Single().Material,root.Materials[2]) ||
   !ReferenceEquals(root.Materials[2].Maps.Single().Material,root.Materials[1]))
    throw new InvalidDataException("GR2 pointer identity or cycle not preserved");
Console.WriteLine("KOS_SOURCE_MATERIAL_FILE_READ materials=3 textures=2 bindings=2 cycle=preserved");
using var exporter=new GrannyGLTF(root,new GrannyGLTFOptions());
exporter.Write(args[1]);
