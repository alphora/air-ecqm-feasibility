<#
.SYNOPSIS
Builds the knowledge bases for the cqf-skills plugin skills without bash (Windows fallback).

.DESCRIPTION
Native PowerShell version of scripts/build_skill_kbs.py. It repeats the steps of the
skills' own build scripts (usqualitycore and uscore build-kb.sh, cql fetch-spec.sh, cql-ig
build-kb.sh) using Invoke-WebRequest, the tar.exe that ships with Windows 10 and later, and
the skills' Python converters run with this project's uv Python. Use it when Git Bash is not
available. See docs/adr/0011-depend-on-cqf-skills.md.

The installed plugins are found under $HOME\.claude\plugins\cache\cqf-skills (or
$env:CLAUDE_CONFIG_DIR), using the version folder that matches the commit pinned in
.claude/settings.json. Knowledge bases that are already built are skipped.

Status: written to mirror the .sh scripts, but not yet tested on Windows. Report problems.

.PARAMETER Force
Rebuild every knowledge base even if it is already built.

.PARAMETER Check
Only report which knowledge bases are built. Exits with code 1 if any is missing.

.EXAMPLE
.\scripts\build-skill-kbs.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\scripts\build-skill-kbs.ps1 -Force

.EXAMPLE
.\scripts\build-skill-kbs.ps1 -Check
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with the progress bar
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Marketplace = 'cqf-skills'

function Get-PinnedRef {
    $settings = Join-Path $RepoRoot '.claude\settings.json'
    if (-not (Test-Path $settings)) { return $null }
    $json = Get-Content -Raw -Encoding UTF8 $settings | ConvertFrom-Json
    try { return $json.extraKnownMarketplaces.$Marketplace.source.ref } catch { return $null }
}

function Get-PluginDir([string]$Plugin, [string]$Ref) {
    $base = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
    $root = Join-Path $base "plugins\cache\$Marketplace\$Plugin"
    if (-not (Test-Path $root)) {
        throw "The plugin '$Plugin@$Marketplace' is not installed. Run: claude plugin install $Plugin@$Marketplace --scope project (see docs/setup.md)."
    }
    $versions = @(Get-ChildItem -Directory $root)
    if ($Ref) {
        foreach ($v in $versions) {
            if ($v.Name.Length -ge 7 -and $Ref.StartsWith($v.Name)) { return $v.FullName }
        }
        throw "The plugin '$Plugin@$Marketplace' is installed but not at the pinned version $($Ref.Substring(0, 12)). Run: claude plugin marketplace update $Marketplace, then reinstall the plugin."
    }
    if ($versions.Count -eq 0) { throw "No version of '$Plugin@$Marketplace' found in $root." }
    return ($versions | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}

# name, plugin, files that exist once built (relative to the skill folder)
$Skills = @(
    @{ Name = 'usqualitycore'; Plugin = 'fhir'; Markers = @('resources\profiles\0.5.0\README.md') },
    @{ Name = 'uscore'; Plugin = 'fhir'; Markers = @('resources\profiles\6.1.0\README.md', 'resources\profiles\9.0.0\README.md') },
    @{ Name = 'cql'; Plugin = 'cql'; Markers = @('resources\spec\1.4\INDEX.md', 'resources\spec\1.5.3\INDEX.md', 'resources\spec\2.0.0\INDEX.md', 'resources\spec\cql-tests\REF') },
    @{ Name = 'cql-ig'; Plugin = 'cql'; Markers = @('resources\profiles\concise\VERSIONS') }
)

function Test-Built($Skill, [string]$Folder) {
    foreach ($m in $Skill.Markers) {
        if (-not (Test-Path (Join-Path $Folder $m) -PathType Leaf)) { return $false }
    }
    return $true
}

function Get-Python {
    $venv = Join-Path $RepoRoot '.venv\Scripts\python.exe'
    if (Test-Path $venv) { return $venv }
    $py = & uv run --project $RepoRoot python -c "import sys; print(sys.executable)"
    if ($LASTEXITCODE -ne 0 -or -not $py) { throw 'Could not find the uv Python. Run: uv sync' }
    return ($py | Select-Object -Last 1).Trim()
}

function Get-File([string]$Url, [string]$OutFile) {
    Invoke-WebRequest -Uri $Url -OutFile $OutFile -UseBasicParsing
}

function Expand-Tar([string]$Archive, [string]$Dest, [int]$Strip = 0) {
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $tarArgs = @('-xzf', $Archive, '-C', $Dest)
    if ($Strip -gt 0) { $tarArgs += "--strip-components=$Strip" }
    & tar.exe @tarArgs
    if ($LASTEXITCODE -ne 0) { throw "tar.exe failed extracting $Archive" }
}

function Invoke-Py([string[]]$PyArgs) {
    & $script:Python @PyArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Python failed: $($PyArgs -join ' ')" }
}

function Count-Md([string]$Dir) { @(Get-ChildItem -Path $Dir -Filter '*.md' -File).Count }

# --- builders: each mirrors the skill's .sh script ---------------------------------------

function Build-PackageProfiles([string]$Folder, [string]$Package, [string[]]$Versions, [string[]]$ExtraArgs) {
    # usqualitycore and uscore build-kb.sh
    $profiles = Join-Path $Folder 'resources\profiles'
    $work = Join-Path ([IO.Path]::GetTempPath()) ("skillkb-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
        if (Test-Path $profiles) { Remove-Item -Recurse -Force $profiles }
        New-Item -ItemType Directory -Force -Path $profiles | Out-Null
        foreach ($version in $Versions) {
            Write-Host "Fetching $Package $version"
            $archive = Join-Path $work "$version.tgz"
            Get-File "https://packages.fhir.org/$Package/$version" $archive
            Expand-Tar $archive (Join-Path $work $version)
            Write-Host "Rendering $version"
            $out = Join-Path $profiles $version
            $pyArgs = @((Join-Path $Folder 'scripts\convert-resource-to-markdown.py'),
                '--package-dir', (Join-Path $work "$version\package"),
                '--output', $out, '--naming', 'id') + $ExtraArgs
            Invoke-Py $pyArgs
            Write-Host "  $(Count-Md $out) files in $out"
        }
    } finally {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }
}

function Build-Cql([string]$Folder) {
    # cql fetch-spec.sh
    $specDir = Join-Path $Folder 'resources\spec'
    $work = Join-Path ([IO.Path]::GetTempPath()) ("skillkb-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $work, $specDir | Out-Null
    try {
        Get-ChildItem -Path $specDir -Filter 'CHANGES-*.md' -File | Remove-Item -Force
        # label | ref | pages directory | published base URL (oldest first)
        $versions = @(
            @('1.4', 'v1.4-release', 'spec/site/STU4', 'https://cql.hl7.org/STU4'),
            @('1.5.3', 'v1.5.3', 'input/pages', 'https://cql.hl7.org/N1A'),
            @('2.0.0', '2e191f8f2f96892c1c33fdcdf2f1d210f9df201f', 'input/pages', 'https://cql.hl7.org')
        )
        $prev = $null
        foreach ($v in $versions) {
            $label, $ref, $pages, $base = $v
            Write-Host "Fetching CQL $label ($ref)"
            $archive = Join-Path $work "$label.tgz"
            Get-File "https://codeload.github.com/HL7/cql/tar.gz/$ref" $archive
            $src = Join-Path $work $label
            Expand-Tar $archive $src 1
            Invoke-Py @((Join-Path $Folder 'scripts\split_spec.py'), $src, $pages, $specDir, $label, $base, $ref)
            if ($prev) {
                Invoke-Py @((Join-Path $Folder 'scripts\diff_spec_versions.py'), $specDir, $prev, $label)
            }
            $prev = $label
        }
        $testsRef = '5747d2b72f29d733fbc114383c4a15a30999ffaf'
        Write-Host "Fetching cqframework/cql-tests ($testsRef)"
        $testsOut = Join-Path $specDir 'cql-tests'
        if (Test-Path $testsOut) { Remove-Item -Recurse -Force $testsOut }
        New-Item -ItemType Directory -Force -Path $testsOut | Out-Null
        $archive = Join-Path $work 'cql-tests.tgz'
        Get-File "https://codeload.github.com/cqframework/cql-tests/tar.gz/$testsRef" $archive
        $testsSrc = Join-Path $work 'cql-tests'
        Expand-Tar $archive $testsSrc 1
        Copy-Item (Join-Path $testsSrc 'tests\cql\*.xml') $testsOut
        [IO.File]::WriteAllText((Join-Path $testsOut 'REF'), "$testsRef`n")
    } finally {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }
}

function Build-CqlIg([string]$Folder) {
    # cql-ig build-kb.sh
    $profiles = Join-Path $Folder 'resources\profiles'
    $fullSource = Join-Path $profiles 'full-source'
    $concise = Join-Path $profiles 'concise'
    $work = Join-Path ([IO.Path]::GetTempPath()) ("skillkb-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
        foreach ($d in @($fullSource, $concise)) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }
        New-Item -ItemType Directory -Force -Path $fullSource | Out-Null
        $packages = @(, @('hl7.fhir.uv.cql', '2.0.0'))
        $versionLines = ''
        foreach ($p in $packages) {
            $name, $version = $p
            Write-Host "Fetching $name $version"
            $archive = Join-Path $work "$name.tgz"
            Get-File "https://packages.fhir.org/$name/$version" $archive
            $dest = Join-Path $work $name
            Expand-Tar $archive $dest
            $files = @(Get-ChildItem -Path (Join-Path $dest 'package') -Filter '*.json' -File) +
                @(Get-ChildItem -Path (Join-Path $dest 'package\example') -Filter '*.json' -File -ErrorAction SilentlyContinue)
            foreach ($f in $files) {
                if ($f.Name -eq 'package.json' -or $f.Name -eq '.index.json') { continue }
                Copy-Item $f.FullName (Join-Path $fullSource "${name}_$($f.Name)")
            }
            $versionLines += "$name $version`n"
        }
        [IO.File]::WriteAllText((Join-Path $fullSource 'VERSIONS'), $versionLines)
        Write-Host "  $(@(Get-ChildItem -Path $fullSource -Filter '*.json' -File).Count) resources"
        Write-Host 'Rendering concise markdown'
        Invoke-Py @((Join-Path $Folder 'scripts\convert-resource-to-markdown.py'),
            '--input', $fullSource, '--output', $concise)
        Copy-Item (Join-Path $fullSource 'VERSIONS') (Join-Path $concise 'VERSIONS')
        Write-Host "  $(Count-Md $concise) files in $concise"
    } finally {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }
}

# --- main ------------------------------------------------------------------------------------

$ref = Get-PinnedRef
Write-Host "cqf-skills pinned commit: $(if ($ref) { $ref } else { '(none pinned)' })"

$folders = @{}
$missing = 0
foreach ($s in $Skills) {
    try {
        $folders[$s.Name] = Join-Path (Get-PluginDir $s.Plugin $ref) "skills\$($s.Name)"
        if (-not (Test-Path $folders[$s.Name])) { throw "Skill folder not found: $($folders[$s.Name])" }
    } catch {
        $folders[$s.Name] = $null
        if ($Check) { Write-Host "  $($s.Name.PadRight(14)) MISSING ($($_.Exception.Message))"; $missing++ }
        else { Write-Host "Error: $($_.Exception.Message)"; exit 2 }
    }
}

if ($Check) {
    foreach ($s in $Skills) {
        $folder = $folders[$s.Name]
        if (-not $folder) { continue }
        if (Test-Built $s $folder) { Write-Host "  $($s.Name.PadRight(14)) built" }
        else { Write-Host "  $($s.Name.PadRight(14)) MISSING (not built)"; $missing++ }
    }
    if ($missing -gt 0) { Write-Host 'Run: .\scripts\build-skill-kbs.ps1'; exit 1 }
    Write-Host 'All skill knowledge bases are built.'
    exit 0
}

$script:Python = Get-Python
$env:PYTHONUTF8 = '1'
Write-Host "Using Python: $script:Python"

$failed = @()
foreach ($s in $Skills) {
    $folder = $folders[$s.Name]
    if ((Test-Built $s $folder) -and -not $Force) {
        Write-Host "[skip] $($s.Name): already built. Use -Force to rebuild."
        continue
    }
    Write-Host "[build] $($s.Name). This downloads files and can take a minute."
    $watch = [Diagnostics.Stopwatch]::StartNew()
    try {
        switch ($s.Name) {
            'usqualitycore' { Build-PackageProfiles $folder 'fhir.onc.us-quality-core' @('0.5.0') @('--flag-uqc') }
            'uscore' { Build-PackageProfiles $folder 'hl7.fhir.us.core' @('6.1.0', '9.0.0') @() }
            'cql' { Build-Cql $folder }
            'cql-ig' { Build-CqlIg $folder }
        }
        if (-not (Test-Built $s $folder)) { throw 'expected output files are missing' }
        Write-Host ("[done] $($s.Name): {0:N0} s" -f $watch.Elapsed.TotalSeconds)
    } catch {
        Write-Host "[FAILED] $($s.Name): $($_.Exception.Message)"
        $failed += $s.Name
    }
}
if ($failed.Count -gt 0) {
    Write-Host "Failed: $($failed -join ', '). Check your internet connection and proxy, then run this again."
    exit 1
}
Write-Host 'All skill knowledge bases are built.'
