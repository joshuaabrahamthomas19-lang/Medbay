$root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$frontendDataDir = Join-Path $root 'frontend\src\data'
$ddSourceDir = Join-Path $root 'data\reference'
$ddFiles = @(
  'ddinter_downloads_code_A.csv',
  'ddinter_downloads_code_B.csv',
  'ddinter_downloads_code_D.csv',
  'ddinter_downloads_code_H.csv',
  'ddinter_downloads_code_L.csv',
  'ddinter_downloads_code_P.csv',
  'ddinter_downloads_code_R.csv',
  'ddinter_downloads_code_V.csv'
)

$interactions = [System.Collections.Generic.List[object]]::new()
$pairSet = [System.Collections.Generic.HashSet[string]]::new()
$drugSet = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)

foreach ($f in $ddFiles) {
  $path = Join-Path $ddSourceDir $f
  if (!(Test-Path $path)) {
    $path = Join-Path $root $f
  }
  Import-Csv $path | ForEach-Object {
    $a = $_.Drug_A.Trim()
    $b = $_.Drug_B.Trim()
    $level = $_.Level.Trim()
    if ([string]::IsNullOrWhiteSpace($a) -or [string]::IsNullOrWhiteSpace($b) -or [string]::IsNullOrWhiteSpace($level)) {
      return
    }

    $sorted = @($a.ToLowerInvariant(), $b.ToLowerInvariant()) | Sort-Object
    $key = "$($sorted[0])|$($sorted[1])"

    if ($pairSet.Add($key)) {
      $interactions.Add([PSCustomObject]@{ drugA = $a; drugB = $b; level = $level })
    }

    [void]$drugSet.Add($a)
    [void]$drugSet.Add($b)
  }
}

$xmlPath = Join-Path $root 'data\raw\full database.xml'
if (!(Test-Path $xmlPath)) {
  $xmlPath = Join-Path $root 'full database.xml'
}
$settings = New-Object System.Xml.XmlReaderSettings
$settings.DtdProcessing = [System.Xml.DtdProcessing]::Ignore
$reader = [System.Xml.XmlReader]::Create($xmlPath, $settings)
$drugbank = [System.Collections.Generic.List[object]]::new()

while ($reader.Read()) {
  if ($reader.NodeType -eq [System.Xml.XmlNodeType]::Element -and $reader.LocalName -eq 'drug') {
    $subtree = $reader.ReadSubtree()
    $name = $null
    $description = $null

    while ($subtree.Read()) {
      if ($subtree.NodeType -eq [System.Xml.XmlNodeType]::Element -and $subtree.LocalName -eq 'name' -and -not $name) {
        $name = $subtree.ReadElementContentAsString()
      }

      if ($subtree.NodeType -eq [System.Xml.XmlNodeType]::Element -and $subtree.LocalName -eq 'description' -and -not $description) {
        $description = $subtree.ReadElementContentAsString()
      }

      if ($name -and $description) {
        break
      }
    }

    $subtree.Close()

    if ($name -and $drugSet.Contains($name)) {
      $desc = [regex]::Replace($description, '\s+', ' ').Trim()
      if ($desc.Length -gt 220) {
        $desc = $desc.Substring(0, 220) + '...'
      }

      $drugbank.Add([PSCustomObject]@{ name = $name; description = $desc })

      if ($drugbank.Count -ge 900) {
        break
      }
    }
  }
}

$reader.Close()
$out = [PSCustomObject]@{
  interactions = $interactions | Select-Object -First 12000
  drugbank = $drugbank
}

$outPath = Join-Path $frontendDataDir 'drugSafetyGenerated.json'
$out | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 $outPath
Write-Output "Wrote interactions=$($out.interactions.Count) drugbank=$($out.drugbank.Count) to $outPath"