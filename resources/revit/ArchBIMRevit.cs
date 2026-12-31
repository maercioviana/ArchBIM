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

        static Family Carregar(Document doc, string origem)
        {
            using (var t = Abrir(doc))
            {
                if (!doc.LoadFamily(origem, new Sobrescrever(), out var familia) || familia == null)
                    throw new Exception("o Revit não conseguiu carregar a família");
                if (familia.FamilyCategory == null || familia.FamilyCategory.CategoryType != CategoryType.Model)
                    throw new Exception("não é um objeto 3D (anotação, perfil, carimbo ou detalhe)");
                t.Commit();
                return familia;
            }
        }

        // Os parâmetros próprios do Revit mudam de nome com o idioma dele, e o catálogo (.txt) de outro idioma
        // é ignorado sem aviso: todos os tipos ficam com a mesma medida. Aqui a coluna é achada pelo nome em inglês ou português.
        static readonly Dictionary<string, BuiltInParameter> Proprios = new Dictionary<string, BuiltInParameter>(StringComparer.OrdinalIgnoreCase)
        {
            ["Width"] = BuiltInParameter.FAMILY_WIDTH_PARAM, ["Largura"] = BuiltInParameter.FAMILY_WIDTH_PARAM,
            ["Height"] = BuiltInParameter.FAMILY_HEIGHT_PARAM, ["Altura"] = BuiltInParameter.FAMILY_HEIGHT_PARAM,
            ["Thickness"] = BuiltInParameter.FAMILY_THICKNESS_PARAM, ["Espessura"] = BuiltInParameter.FAMILY_THICKNESS_PARAM,
            ["Depth"] = BuiltInParameter.GENERIC_DEPTH, ["Profundidade"] = BuiltInParameter.GENERIC_DEPTH,
            ["Rough Width"] = BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM, ["Rough Height"] = BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM,
        };
        static readonly Dictionary<string, double> EmPes = new Dictionary<string, double>(StringComparer.OrdinalIgnoreCase)
        {
            ["millimeters"] = 0.001 / Metro, ["centimeters"] = 0.01 / Metro, ["meters"] = 1 / Metro, ["inches"] = 1 / 12.0, ["feet"] = 1,
        };

        static List<string[]> Catalogo(string origem)
        {
            var arquivo = Path.ChangeExtension(origem, ".txt");
            if (!File.Exists(arquivo)) return new List<string[]>();
            string texto;
            try { using (var r = new StreamReader(arquivo, new System.Text.UTF8Encoding(false, true), true)) texto = r.ReadToEnd(); }
            catch (System.Text.DecoderFallbackException) { texto = File.ReadAllText(arquivo, System.Text.Encoding.Latin1); }
            return texto.Split('\n').Where(l => l.Trim() != "").Select(l => System.Text.RegularExpressions.Regex
                .Split(l.Trim('\r'), ",(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)")
                .Select(c => c.Trim().Trim('"').Replace("\"\"", "\"")).ToArray()).ToList();
        }

        // Devolve as medidas do catálogo que não puderam ser aplicadas.
        static List<string> AplicarCatalogo(FamilySymbol simbolo, List<string[]> catalogo)
        {
            var faltam = new List<string>();
            var linha = catalogo.Skip(1).FirstOrDefault(l => l[0] == simbolo.Name);
            for (var i = 1; linha != null && i < Math.Min(linha.Length, catalogo[0].Length); i++)
            {
                var coluna = catalogo[0][i].Split(new[] { "##" }, StringSplitOptions.None);        // nome##tipo##unidade
                if (coluna.Length < 3 || !coluna[1].Equals("length", StringComparison.OrdinalIgnoreCase)
                    || simbolo.LookupParameter(coluna[0]) != null) continue;
                var parametro = Proprios.TryGetValue(coluna[0], out var qual) ? simbolo.get_Parameter(qual) : null;
                if (parametro == null || parametro.IsReadOnly || !EmPes.TryGetValue(coluna[2], out var fator)
                    || !double.TryParse(linha[i], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var valor)
                    || !parametro.Set(valor * fator)) faltam.Add(coluna[0]);
            }
            return faltam;
        }

        static void Ler(Application app, string origem, Dictionary<string, object> dados, string modelo = null)
        {
            var doc = modelo == null ? app.NewProjectDocument(UnitSystem.Metric) : app.NewProjectDocument(modelo);
            var outroModelo = false;
            try
            {
                var familia = Carregar(doc, origem);
                var ids = familia.GetFamilySymbolIds().ToList();
                var catalogo = Catalogo(origem);
                // O projeto vazio não traz tipo de telhado; o modelo padrão do Revit traz.
                outroModelo = modelo == null && Apoio(familia) == 4 && TipoDeTelhado(doc) == null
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
                foreach (var id in ids.Take(MaximoTipos))
                    using (var t = Abrir(doc))              // sem Commit: a peça some no fim do bloco
                        tipos.Add(LerTipo(doc, familia, (FamilySymbol)doc.GetElement(id), nivel, vista, catalogo));
                dados["categoria"] = familia.FamilyCategory.Name;
                dados["total"] = ids.Count;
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

        static Dictionary<string, object> LerTipo(Document doc, Family familia, FamilySymbol simbolo, Level nivel, View3D vista,
                                                  List<string[]> catalogo)
        {
            var saida = new Dictionary<string, object> { ["nome"] = simbolo.Name };
            var corpos = new List<object>();
            var materiais = new Dictionary<string, object>();
            try
            {
                if (!simbolo.IsActive) simbolo.Activate();
                saida["faltam"] = AplicarCatalogo(simbolo, catalogo);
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

        static RoofType TipoDeTelhado(Document doc)      // com camadas: a claraboia não entra no envidraçado
        {
            return new FilteredElementCollector(doc).OfClass(typeof(RoofType)).Cast<RoofType>().FirstOrDefault(r => r.GetCompoundStructure() != null);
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
                var linhas = new ModelCurveArray();         // o Revit recusa nulo aqui
                foreach (var l in lados) curvas.Append(l);
                return doc.Create.NewFootPrintRoof(curvas, nivel, TipoDeTelhado(doc), out linhas);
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
