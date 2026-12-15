# Infrastructure

The SAM template is `template.yaml` at the repository root, the same place OceanView-API keeps its template. SAM packages `CodeUri` relative to that file, so the template does not live in this folder.

This stack is `oceanview-agent`. It does not modify the `oceanview-api` stack.

`ScheduleEnabled` defaults to `true`. The weekday rule is 7:00 PM America/New_York and runs `action=nightly`. That writes a research report. It does not edit the alarm. Deploy with `.\scripts\deploy.ps1`.
