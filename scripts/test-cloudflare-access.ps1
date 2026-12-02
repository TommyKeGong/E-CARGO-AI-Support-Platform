$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Invoke-BackendHealthRequest {
    param([System.Collections.IDictionary]$Headers)

    try {
        $result = Invoke-WebRequest `
            -UseBasicParsing `
            -Uri 'https://ecargo-api-dev.kegong.dev/health' `
            -Method Get `
            -Headers $Headers `
            -MaximumRedirection 0 `
            -TimeoutSec 15
        return [PSCustomObject]@{
            StatusCode = [int]$result.StatusCode
            Content = $result.Content
        }
    }
    catch {
        $response = $_.Exception.Response
        if ($response -and $response.StatusCode) {
            return [PSCustomObject]@{
                StatusCode = [int]$response.StatusCode
                Content = $null
            }
        }
        throw
    }
}

$clientId = $env:ECARGO_API_ACCESS_CLIENT_ID
$clientSecret = $env:ECARGO_API_ACCESS_CLIENT_SECRET
$failed = $false

try {
    if ([string]::IsNullOrWhiteSpace($clientId) -or [string]::IsNullOrWhiteSpace($clientSecret)) {
        throw 'Set ECARGO_API_ACCESS_CLIENT_ID and ECARGO_API_ACCESS_CLIENT_SECRET in this PowerShell process first.'
    }

    $anonymous = Invoke-BackendHealthRequest -Headers @{}
    if ($anonymous.StatusCode -in @(401, 403)) {
        Write-Output "Anonymous backend request was blocked (HTTP $($anonymous.StatusCode))."
    }
    else {
        Write-Output "Anonymous backend request was not rejected as expected (HTTP $($anonymous.StatusCode))."
        $failed = $true
    }

    if ($clientSecret.Length -gt 0) {
        $badSecret = $clientSecret + 'x'
        $badHeaders = @{
            'CF-Access-Client-Id' = $clientId
            'CF-Access-Client-Secret' = $badSecret
        }
        $invalid = Invoke-BackendHealthRequest -Headers $badHeaders
        if ($invalid.StatusCode -in @(401, 403)) {
            Write-Output "Invalid service-token request was blocked (HTTP $($invalid.StatusCode))."
        }
        else {
            Write-Output "Invalid service-token request was not rejected as expected (HTTP $($invalid.StatusCode))."
            $failed = $true
        }
    }

    $validHeaders = @{
        'CF-Access-Client-Id' = $clientId
        'CF-Access-Client-Secret' = $clientSecret
    }
    $authenticated = Invoke-BackendHealthRequest -Headers $validHeaders
    if ($authenticated.StatusCode -ne 200) {
        Write-Output "Authenticated backend health check failed (HTTP $($authenticated.StatusCode))."
        $failed = $true
    }
    else {
        $health = $authenticated.Content | ConvertFrom-Json
        if ($health.status -ne 'healthy') {
            Write-Output 'Backend returned HTTP 200 with an unexpected health payload.'
            $failed = $true
        }
        else {
            Write-Output 'Authenticated backend health check passed (HTTP 200, healthy).'
        }
    }
}
catch {
    Write-Output "Backend Access checks could not complete ($($_.Exception.GetType().Name))."
    $failed = $true
}
finally {
    Remove-Item Env:ECARGO_API_ACCESS_CLIENT_ID -ErrorAction SilentlyContinue
    Remove-Item Env:ECARGO_API_ACCESS_CLIENT_SECRET -ErrorAction SilentlyContinue
    $clientId = $null
    $clientSecret = $null
    $badSecret = $null
    $badHeaders = $null
    $validHeaders = $null
    $authenticated = $null
}

if ($failed) {
    $global:LASTEXITCODE = 1
}
else {
    $global:LASTEXITCODE = 0
}
