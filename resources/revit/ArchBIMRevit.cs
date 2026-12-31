// SPDX-License-Identifier: GPL-3.0-or-later
// Roda dentro do Revit, só quando o ArchBIM o abre com a variável ARCHBIM_RFA_PEDIDO; fora disso não faz nada.
// Cada família entra num projeto vazio, que é descartado: o arquivo original não é alterado.
// Depois de mudar este arquivo, rode compilar.py (ao lado).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using Autodesk.Revit.ApplicationServices;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Events;
using Autodesk.Revit.DB.Structure;
using Autodesk.Revit.UI;

namespace ArchBIM
{
    public class Leitor : IExternalApplication
    {
        const double Metro = 0.3048;            // o Revit trabalha em pés
        const int MaximoTipos = 60;             // shortcut: famílias de perfis têm centenas de tipos; aumentar se fizer falta
        static readonly double Vao = 3.0 / Metro;
        UIControlledApplication interfaceRevit;

        [DllImport("user32.dll")]
        static extern bool PostMessage(IntPtr janela, uint mensagem, IntPtr w, IntPtr l);

        public Result OnStartup(UIControlledApplication app)
        {
            if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("ARCHBIM_RFA_PEDIDO"))) return Result.Succeeded;
            interfaceRevit = app;
            app.ControlledApplication.ApplicationInitialized += Pronto;
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication app) { return Result.Succeeded; }

        void Pronto(object quem, ApplicationInitializedEventArgs e)
        {
            try
            {
                using (var pedido = JsonDocument.Parse(File.ReadAllText(Environment.GetEnvironmentVariable("ARCHBIM_RFA_PEDIDO"))))
                    foreach (var item in pedido.RootElement.EnumerateArray())
                        Converter((Application)quem, item.GetProperty("origem").GetString(), item.GetProperty("saida").GetString());
            }
            finally
            {
                PostMessage(interfaceRevit.MainWindowHandle, 0x0010, IntPtr.Zero, IntPtr.Zero);      // WM_CLOSE
            }
        }

        static void Converter(Application app, string origem, string saida)
        {
            var dados = new Dictionary<string, object>();
            try { Ler(app, origem, dados); }
            catch (Exception erro) { dados["erro"] = erro.Message; }
            File.WriteAllText(saida + ".tmp", JsonSerializer.Serialize(dados));
            File.Move(saida + ".tmp", saida, true);
        }

        class Sobrescrever : IFamilyLoadOptions
        {
            public bool OnFamilyFound(bool emUso, out bool valores) { valores = true; return true; }
            public bool OnSharedFamilyFound(Family f, bool emUso, out FamilySource fonte, out bool valores)
            {
                fonte = FamilySource.Family; valores = true; return true;
            }
        }

        // Com catálogo de tipos (.txt ao lado), LoadFamily cria todos os tipos com as medidas do primeiro:
        // ali só servem os nomes, e cada tipo é carregado à parte.
        static Family Carregar(Document doc, string origem, out List<ElementId> tipos, out int total)
        {
            Family familia = null;
            var nomes = new List<string>();
            using (var t = Abrir(doc))
            {
                if (!doc.LoadFamily(origem, new Sobrescrever(), out familia) || familia == null)
                    throw new Exception("o Revit não conseguiu carregar a família");
                if (familia.FamilyCategory == null || familia.FamilyCategory.CategoryType != CategoryType.Model)
                    throw new Exception("não é um objeto 3D (anotação, perfil, carimbo ou detalhe)");
                tipos = familia.GetFamilySymbolIds().ToList();
                total = tipos.Count;
                tipos = tipos.Take(MaximoTipos).ToList();
                if (!File.Exists(Path.ChangeExtension(origem, ".txt"))) { t.Commit(); return familia; }
                nomes = tipos.Select(id => doc.GetElement(id).Name).ToList();
            }
            tipos = new List<ElementId>();
            using (var t = Abrir(doc))
            {
                foreach (var nome in nomes)
                    if (doc.LoadFamilySymbol(origem, nome, new Sobrescrever(), out var simbolo) && simbolo != null)
                    {
                        tipos.Add(simbolo.Id);
                        familia = simbolo.Family;
                    }
                if (tipos.Count == 0) throw new Exception("o Revit não conseguiu ler o catálogo de tipos (.txt) da família");
                t.Commit();
            }
            return familia;
        }

        static void Ler(Application app, string origem, Dictionary<string, object> dados, string modelo = null)
        {
            var doc = modelo == null ? app.NewProjectDocument(UnitSystem.Metric) : app.NewProjectDocument(modelo);
            var outroModelo = false;
            try
            {
                var familia = Carregar(doc, origem, out var ids, out var total);
                // O projeto vazio não traz tipo de telhado; o modelo padrão do Revit traz.
                outroModelo = modelo == null && Apoio(familia) == 4 && Primeiro(doc, typeof(RoofType)) == ElementId.InvalidElementId
                              && File.Exists(app.DefaultProjectTemplate);
                if (outroModelo) return;
                Level nivel;
                View3D vista;
                using (var t = Abrir(doc))
                {
                    nivel = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>()
                        .OrderBy(n => Math.Abs(n.Elevation)).FirstOrDefault() ?? Level.Create(doc, 0);
                    var tipo3d = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>()
                        .First(v => v.ViewFamily == ViewFamily.ThreeDimensional);
                    vista = View3D.CreateIsometric(doc, tipo3d.Id);
                    vista.DetailLevel = ViewDetailLevel.Fine;
                    t.Commit();
                }
                var tipos = new List<object>();
                foreach (var id in ids)
                    using (var t = Abrir(doc))              // sem Commit: a peça some no fim do bloco
                        tipos.Add(LerTipo(doc, familia, (FamilySymbol)doc.GetElement(id), nivel, vista));
                dados["categoria"] = familia.FamilyCategory.Name;
                dados["total"] = total;
                dados["tipos"] = tipos;
            }
            finally
            {
                doc.Close(false);
                if (outroModelo) Ler(app, origem, dados, app.DefaultProjectTemplate);
            }
        }

        static Transaction Abrir(Document doc)
        {
            var t = new Transaction(doc, "ArchBIM");
            t.Start();
            t.SetFailureHandlingOptions(t.GetFailureHandlingOptions().SetFailuresPreprocessor(new SemAvisos()));
            return t;
        }

        class SemAvisos : IFailuresPreprocessor
        {
            public FailureProcessingResult PreprocessFailures(FailuresAccessor a)
            {
                a.DeleteAllWarnings();
                return FailureProcessingResult.Continue;
            }
        }

        static Dictionary<string, object> LerTipo(Document doc, Family familia, FamilySymbol simbolo, Level nivel, View3D vista)
        {
            var saida = new Dictionary<string, object> { ["nome"] = simbolo.Name };
            var corpos = new List<object>();
            var materiais = new Dictionary<string, object>();
            try
            {
                if (!simbolo.IsActive) simbolo.Activate();
                doc.Regenerate();
                var opcoes = new Options { View = vista };
                FamilyInstance peca = null;
                using (var tentativa = new SubTransaction(doc))
                {
                    tentativa.Start();
                    try { peca = Colocar(doc, familia, simbolo, nivel); doc.Regenerate(); tentativa.Commit(); }
                    catch (Exception erro) { peca = null; saida["solta"] = erro.Message; tentativa.RollBack(); }
                }
                if (peca != null) Peca(doc, peca, opcoes, corpos, materiais);
                saida["pousar"] = Apoio(familia) == 3 || Apoio(familia) == 4;        // sem o forro ou o telhado, a altura não diz nada
                if (corpos.Count == 0) Geometria(doc, simbolo.get_Geometry(opcoes), familia.FamilyCategory, corpos, materiais);
            }
            catch (Exception erro) { saida["erro"] = erro.Message; }
            saida["corpos"] = corpos;
            saida["materiais"] = materiais;
            return saida;
        }

        // Onde a família se apoia: 1 parede, 2 piso, 3 forro, 4 telhado, 5 face.
        static int Apoio(Family familia)
        {
            return familia.get_Parameter(BuiltInParameter.FAMILY_HOSTING_BEHAVIOR)?.AsInteger() ?? 0;
        }

        static ElementId Primeiro(Document doc, Type classe)
        {
            return new FilteredElementCollector(doc).OfClass(classe).FirstElementId();
        }

        // Uma parede, um piso, um forro ou um telhado em volta da origem; a geometria dele não é lida.
        static Element Suporte(Document doc, int apoio, Level nivel)
        {
            if (apoio == 1)
                return Wall.Create(doc, Line.CreateBound(new XYZ(-2 * Vao, 0, 0), new XYZ(2 * Vao, 0, 0)),
                                   new FilteredElementCollector(doc).OfClass(typeof(WallType)).Cast<WallType>().First(w => w.Kind == WallKind.Basic).Id,
                                   nivel.Id, 2 * Vao, 0, false, false);
            var q = new[] { new XYZ(-Vao, -Vao, 0), new XYZ(Vao, -Vao, 0), new XYZ(Vao, Vao, 0), new XYZ(-Vao, Vao, 0) };
            var lados = Enumerable.Range(0, 4).Select(i => (Curve)Line.CreateBound(q[i], q[(i + 1) % 4])).ToList();
            var contorno = new List<CurveLoop> { CurveLoop.Create(lados) };
            if (apoio == 3) return Ceiling.Create(doc, contorno, Primeiro(doc, typeof(CeilingType)), nivel.Id);
            if (apoio == 4)
            {
                var curvas = new CurveArray();
                foreach (var l in lados) curvas.Append(l);
                return doc.Create.NewFootPrintRoof(curvas, nivel, (RoofType)doc.GetElement(Primeiro(doc, typeof(RoofType))), out _);
            }
            return Floor.Create(doc, contorno, Floor.GetDefaultFloorType(doc, false), nivel.Id);
        }

        static FamilyInstance Colocar(Document doc, Family familia, FamilySymbol simbolo, Level nivel)
        {
            var apoio = Apoio(familia);
            if (familia.FamilyPlacementType == FamilyPlacementType.OneLevelBasedHosted && apoio > 0)
            {
                var suporte = Suporte(doc, apoio, nivel);
                doc.Regenerate();
                return doc.Create.NewFamilyInstance(XYZ.Zero, simbolo, suporte, nivel, StructuralType.NonStructural);
            }
            var eixo = Line.CreateBound(XYZ.Zero, new XYZ(Vao, 0, 0));
            switch (familia.FamilyPlacementType)
            {
                case FamilyPlacementType.CurveDrivenStructural:
                    return doc.Create.NewFamilyInstance(eixo, simbolo, nivel, StructuralType.Beam);
                case FamilyPlacementType.CurveBased:
                    return doc.Create.NewFamilyInstance(eixo, simbolo, nivel, StructuralType.NonStructural);
                case FamilyPlacementType.TwoLevelsBased:
                    return doc.Create.NewFamilyInstance(XYZ.Zero, simbolo, nivel, StructuralType.Column);
                default:
                    return doc.Create.NewFamilyInstance(XYZ.Zero, simbolo, nivel, StructuralType.NonStructural);
            }
        }

        // A peça e as famílias compartilhadas dentro dela, que o Revit trata como peças à parte.
        static void Peca(Document doc, FamilyInstance peca, Options opcoes, List<object> corpos, Dictionary<string, object> materiais)
        {
            Geometria(doc, peca.get_Geometry(opcoes), peca.Category, corpos, materiais);
            foreach (var id in peca.GetSubComponentIds())
                if (doc.GetElement(id) is FamilyInstance dentro) Peca(doc, dentro, opcoes, corpos, materiais);
        }

        static void Geometria(Document doc, GeometryElement geometria, Category categoria, List<object> corpos,
                              Dictionary<string, object> materiais)
        {
            if (geometria == null) return;
            foreach (var g in geometria)
            {
                var estilo = doc.GetElement(g.GraphicsStyleId) as GraphicsStyle;
                var cat = estilo?.GraphicsStyleCategory ?? categoria;
                if (cat != null && cat.BuiltInCategory == BuiltInCategory.OST_LightingFixtureSource) continue;     // o facho de luz
                if (g is GeometryInstance dentro) Geometria(doc, dentro.GetInstanceGeometry(), cat, corpos, materiais);
                else if (g is Mesh malha) corpos.Add(new[] { Malha(doc, malha, malha.MaterialElementId, cat, materiais) });
                else if (g is Solid solido && solido.Faces.Size > 0)
                    corpos.Add(solido.Faces.Cast<Face>().Select(f => new { f, m = f.Triangulate() }).Where(p => p.m != null)
                        .Select(p => Malha(doc, p.m, p.f.MaterialElementId, cat, materiais)).ToArray());
            }
        }

        // {m: material, v: [x, y, z, ...] em metros, t: [a, b, c, ...]}
        static object Malha(Document doc, Mesh malha, ElementId idMaterial, Category cat, Dictionary<string, object> materiais)
        {
            var material = doc.GetElement(idMaterial) as Material ?? cat?.Material ?? cat?.Parent?.Material;
            var nome = material?.Name ?? "";
            if (material != null && !materiais.ContainsKey(nome))
                materiais[nome] = new[] { material.Color.IsValid ? material.Color.Red : 200, material.Color.IsValid ? material.Color.Green : 200,
                                          material.Color.IsValid ? material.Color.Blue : 200, material.Transparency };
            var t = new List<uint>();
            for (var i = 0; i < malha.NumTriangles; i++)
                for (var k = 0; k < 3; k++) t.Add(malha.get_Triangle(i).get_Index(k));
            return new { m = nome, v = malha.Vertices.SelectMany(p => new[] { p.X, p.Y, p.Z }).Select(x => Math.Round(x * Metro, 7)), t };
        }
    }
}
