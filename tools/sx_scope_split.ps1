# Read-only report. No Git commands, profile access, migration, or deletion.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root 'core_knowledge.py'
& python -I -B -X utf8 $script scope
if ($LASTEXITCODE -ne 0) { throw 'Factory scope validation failed.' }
