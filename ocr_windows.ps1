# OCR with the engine built into Windows (Windows.Media.Ocr): local, fast, nothing to install.
# Started once by scene_ocr.py. Reads one image path per line on stdin (UTF-8, base64) and
# answers with one line: "OK <base64 text>" or "ERR <message>". First line: "READY <language>".
$ErrorActionPreference = 'Stop'
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    [void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
    [void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
    [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    function Wait-Op($op, $type) {
        $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
        $t.Wait()
        $t.Result
    }
    # The Spanish engine also reads English; the English one drops accents and the letter n-tilde.
    $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    $lang = @($langs | Where-Object { $_.LanguageTag -like 'es*' })[0]
    if (-not $lang) { $lang = @($langs | Where-Object { $_.LanguageTag -like 'en*' })[0] }
    if (-not $lang) { throw 'no Spanish or English OCR language installed' }
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
    if (-not $engine) { throw 'the OCR engine is not available' }
    [Console]::Out.WriteLine("READY $($lang.LanguageTag)")
} catch {
    [Console]::Out.WriteLine("ERR $($_.Exception.Message -replace '\s+', ' ')")
    exit 1
}
while ($null -ne ($line = [Console]::In.ReadLine())) {
    $stream = $null
    try {
        $path = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line.Trim()))
        $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Wait-Op ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
        $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $text = ($result.Lines | ForEach-Object { $_.Text }) -join "`n"
        $bitmap.Dispose()
        [Console]::Out.WriteLine('OK ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
    } catch {
        [Console]::Out.WriteLine("ERR $($_.Exception.Message -replace '\s+', ' ')")
    } finally {
        if ($stream) { $stream.Dispose() }
    }
}
