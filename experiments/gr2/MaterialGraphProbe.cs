// Verify actual existing parser/exporter using the already qualified author fixture.
// Added material objects are internal metadata fixtures, not a game asset.
using Knit;
using Knit.glTF;
using Knit.TypeDefinitions;

using var input=File.OpenRead(args[0]);
using var reader=new Granny2File(input);
var root=reader.LoadRoot() ?? throw new InvalidDataException("missing root");
var mesh=root.Models.Single().MeshBindings.Single().Mesh!;
var t1=new Texture { Name=@"D:\ymir work\test\a.dds", Width=32, Height=16, SubFormat=1 };
var t2=new Texture { Name=@"D:\ymir work\test\b.tga", Width=16, Height=32, SubFormat=2 };
var shifts=new ComponentInfo();
shifts[0]=16; shifts[1]=8; shifts[2]=0; shifts[3]=24;
var bits=new ComponentInfo();
for(int i=0;i<4;i++) bits[i]=8;
t1.Layout=new TextureLayout { BytesPerPixel=4, ShiftForComponent=shifts, BitsForComponent=bits };
var a=new Material { Name="same",Texture=t1 };
var b=new Material { Name="same" };
var leaf=new Material { Name="nested",Texture=t2 };
b.Maps.Add(new MaterialMap { Usage="Diffuse Color", Material=leaf });
leaf.Maps.Add(new MaterialMap { Usage="fixture-cycle", Material=b });
root.Textures.AddRange([t1,t2]);
root.Materials.AddRange([a,b,leaf]);
mesh.MaterialBindings.Clear();
mesh.MaterialBindings.AddRange([new MaterialBinding {Material=a},new MaterialBinding {Material=b}]);
var topology=mesh.PrimaryTopology!;
var original=topology.Groups.Single();
topology.Groups.Clear();
topology.Groups.Add(new TriMaterialGroup { MaterialIndex=0,Start=original.Start,Count=1 });
topology.Groups.Add(new TriMaterialGroup { MaterialIndex=1,Start=original.Start+1,Count=original.Count-1 });
using var exporter=new GrannyGLTF(root,new GrannyGLTFOptions());
exporter.Write(args[1]);
Console.WriteLine("KOS_SOURCE_MATERIAL_GRAPH_WRITTEN");
