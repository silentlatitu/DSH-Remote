param([Parameter(Mandatory=$true)][string]$Wav)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$out = $Wav + '.txt'
try {
    $ri = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
        Where-Object { $_.Culture.Name -eq 'zh-CN' } | Select-Object -First 1
    if ($null -eq $ri) {
        [System.IO.File]::WriteAllText($out, 'ERR:NO_ZH_RECOGNIZER', [System.Text.Encoding]::UTF8)
        exit 0
    }
    $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($ri)
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.SetInputToWaveFile($Wav)
    $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(12)
    $engine.BabbleTimeout = [TimeSpan]::FromSeconds(10)
    $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(900)
    $result = $engine.Recognize()
    $text = ''
    if ($null -ne $result) { $text = $result.Text }
    [System.IO.File]::WriteAllText($out, $text, [System.Text.Encoding]::UTF8)
    $engine.Dispose()
} catch {
    [System.IO.File]::WriteAllText($out, 'ERR:' + $_.Exception.Message, [System.Text.Encoding]::UTF8)
}
