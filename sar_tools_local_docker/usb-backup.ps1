$source = "$env:USERPROFILE\sar-tools\html_backups"
# USB stick volume label to mirror to (any format: exFAT, FAT32 or NTFS).
# "STBACKUP" fits FAT32's 11-character limit; the old 16-character label is still
# accepted for NTFS sticks set up before. Match is case-insensitive.
$labels = @("STBACKUP", "sar-tools-backup")

while ($true) {
    try {
        $vol = Get-WmiObject Win32_Volume | Where-Object { $labels -contains $_.Label -and $_.DriveLetter } | Select-Object -First 1
        if ($vol) {
            $dest = $vol.DriveLetter + "\sar-backup"
            robocopy $source $dest /E /MIR /XO /NFL /NDL /NJH /NJS /mon:1
        }
    } catch {
        # swallow errors, keep looping
    }
    Start-Sleep -Seconds 10
}
