param($dir)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]|Out-Null
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]|Out-Null
$as=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Aw($op,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($op));$k.Wait(-1)|Out-Null;$k.Result}
[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]|Out-Null
$l=[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages|?{$_.LanguageTag -eq 'en-US'}
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($l)
if(-not $e){$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}
if(-not $e){[Console]::Error.WriteLine("No Windows OCR engine is available"); exit 1}
Get-ChildItem "$dir\*.png"|%{
 $f=Aw ([Windows.Storage.StorageFile]::GetFileFromPathAsync($_.FullName)) ([Windows.Storage.StorageFile])
 $st=Aw ($f.OpenAsync('Read')) ([Windows.Storage.Streams.IRandomAccessStream])
 $d=Aw ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $b=Aw ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $r=Aw ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
 [IO.File]::WriteAllText($_.FullName.Replace('.png','.txt'),(($r.Lines|%{$_.Text}) -join "`n"))
 $st.Dispose()
}
