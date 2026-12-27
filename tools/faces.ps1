# Face boxes for a folder of JPG frames, using the detector built into Windows (nothing to install, works offline).
# Prints one line per frame: "<file name>;x,y,w,h;x,y,w,h", in pixels of the frame.
param([Parameter(Mandatory)][string]$Folder)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
[void][Windows.Media.FaceAnalysis.FaceDetector, Windows.Media.FaceAnalysis, ContentType = WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }
function Wait-Result($Operation, [Type]$Type) {
    $task = $asTask.MakeGenericMethod($Type).Invoke($null, @($Operation))
    $task.Wait()
    $task.Result
}
$detector = Wait-Result ([Windows.Media.FaceAnalysis.FaceDetector]::CreateAsync()) ([Windows.Media.FaceAnalysis.FaceDetector])
$detector.MinDetectableFaceSize = New-Object Windows.Graphics.Imaging.BitmapSize -Property @{ Width = 40; Height = 40 }
foreach ($jpg in Get-ChildItem -LiteralPath $Folder -Filter *.jpg | Sort-Object Name) {
    $file = Wait-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($jpg.FullName)) ([Windows.Storage.StorageFile])
    $stream = Wait-Result ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $gray = [Windows.Graphics.Imaging.SoftwareBitmap]::Convert($bitmap, [Windows.Graphics.Imaging.BitmapPixelFormat]::Gray8)
    $found = Wait-Result ($detector.DetectFacesAsync($gray)) ([System.Collections.Generic.IList[Windows.Media.FaceAnalysis.DetectedFace]])
    $boxes = foreach ($f in $found) { $b = $f.FaceBox; "$($b.X),$($b.Y),$($b.Width),$($b.Height)" }
    (@($jpg.Name) + @($boxes)) -join ';'
    $gray.Dispose(); $bitmap.Dispose(); $stream.Dispose()
}
