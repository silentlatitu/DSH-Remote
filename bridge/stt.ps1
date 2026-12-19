# SPDX-License-Identifier: Apache-2.0
param([Parameter(Mandatory=$true)][string]$AudioPath)
Add-Type -AssemblyName System.Speech
$recognizer = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
    $recognizer.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $recognizer.SetInputToWaveFile((Resolve-Path $AudioPath).Path)
    $timeout = [DateTime]::UtcNow.AddSeconds(45)
    while ([DateTime]::UtcNow -lt $timeout) {
        $result = $recognizer.Recognize([TimeSpan]::FromSeconds(10))
        if ($null -ne $result) {
            [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
            [Console]::Out.Write($result.Text)
            exit 0
        }
    }
    exit 2
} finally {
    $recognizer.Dispose()
}
