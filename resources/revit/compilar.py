# SPDX-License-Identifier: GPL-3.0-or-later
"""Compila ArchBIMRevit.cs. Precisa do Revit 2026 e do Visual Studio Build Tools neste computador."""
import os
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARQUIVOS = Path(os.environ["ProgramFiles"])
REVIT = ARQUIVOS / "Autodesk" / "Revit 2026"
NET = max((ARQUIVOS / "dotnet/shared/Microsoft.NETCore.App").glob("8.*"), key=lambda p: int(p.name.split(".")[2]))
CSC = next(Path(os.environ["ProgramFiles(x86)"]).glob("Microsoft Visual Studio/*/*/MSBuild/Current/Bin/Roslyn/csc.exe"))

refs = [d for padrao in ("System.*.dll", "netstandard.dll", "mscorlib.dll") for d in NET.glob(padrao) if ".Native." not in d.name]
refs += [REVIT / "RevitAPI.dll", REVIT / "RevitAPIUI.dll"]
subprocess.run([str(CSC), "/nologo", "/noconfig", "/nostdlib+", "/target:library", "/optimize+", "/deterministic+", "/langversion:latest",
                "/platform:x64", f"/out:{AQUI / 'ArchBIMRevit.dll'}", *(f"/r:{r}" for r in refs), str(AQUI / "ArchBIMRevit.cs")], check=True)
