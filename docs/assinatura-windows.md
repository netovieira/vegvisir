# Assinatura do instalador Windows (Vegvísir)

Este documento explica como assinar o instalador `.exe` do Vegvísir no
GitHub Actions para reduzir avisos do Windows SmartScreen/Defender e
deixar a procedência do arquivo verificável.

> **Importante (leia antes):**
> - **Certificado autoassinado NÃO resolve** o SmartScreen. Ele até permite
>   assinar o binário, mas o Windows continua mostrando "editor desconhecido"
>   porque a cadeia não aponta para uma Autoridade de Certificação (CA)
>   confiável. Autoassinado só serve para teste local.
> - Para reduzir aviso de SmartScreen de forma real, use um **certificado de
>   Code Signing de uma CA confiável** (OV/EV) ou o **Microsoft Trusted
>   Signing** (Azure). Mesmo com OV, o SmartScreen pode avisar até o
>   instalador ganhar reputação (downloads/tempo). Certificado EV ganha
>   reputação mais rápido.
> - A assinatura prova *origem/integridade* (o arquivo não foi alterado
>   depois de assinado). Ela **não** "marca o app como inofensivo" por si só.
>   Falsos positivos também dependem do conteúdo/heurísticas do antivírus;
>   se houver detecção, envie o `.exe` assinado como falso positivo ao
>   Microsoft Security Intelligence: https://www.microsoft.com/wdsi/filesubmission

## Como o workflow assina

O workflow `.github/workflows/release.yml` (neste repo público de
releases) faz o build no Windows e:

1. **PFX (signtool.exe, via electron-builder)** — se os secrets de PFX
   existirem, ele reconstrói o `.pfx` a partir de base64, exporta
   `CSC_LINK`/`CSC_KEY_PASSWORD` e o **electron-builder** assina o `.exe`
   chamando o `signtool.exe` (Windows SDK) automaticamente.
2. **Azure Trusted Signing (alternativa)** — se os secrets do Azure
   estiverem configurados, o passo `azure/trusted-signing-action` assina
   os `.exe` gerados com o serviço de assinatura confiável da Microsoft.
3. **Verificação** — roda `Get-AuthenticodeSignature` e imprime Status/
   Subject/Issuer. Se não houver certificado confiável configurado, o
   build **não falha**: ele apenas avisa que saiu sem assinatura.

## Opção A — Certificado PFX de uma CA (OV/EV)

1. Compre um certificado de Code Signing (OV ou EV) para
   "Anthero Vieira Neto" (ou o nome jurídico que você for usar como
   publicador). Guarde o arquivo `.pfx` e a senha.
2. Converta o `.pfx` para base64 (uma linha):
   - Linux/macOS: `base64 -w0 seu-certificado.pfx > cert.b64`
   - PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes('seu-certificado.pfx')) > cert.b64`
3. No repo público **netovieira/vegvisir** (Settings > Secrets and variables > Actions), crie:
   - `WINDOWS_CERT_PFX_BASE64` = conteúdo do `cert.b64`
   - `WINDOWS_CERT_PASSWORD`   = senha do `.pfx`
4. Rode o workflow de release. O log mostrará o passo
   "Verificar assinatura Authenticode (Windows)" com `Status : Valid`.

> **Nunca** faça commit do `.pfx` ou da senha no repositório. Eles ficam
> só nos Secrets do GitHub.

## Opção B — Microsoft Trusted Signing (Azure) (recomendado)

É a opção moderna da Microsoft: a chave privada não sai do Azure, e a
assinatura já nasce com cadeia confiável da Microsoft (ajuda no
SmartScreen).

1. Crie uma conta "Trusted Signing" no Azure e um perfil de certificado
   de Code Signing (public trust). Siga o guia oficial da Microsoft.
2. Crie um App Registration (service principal) com permissão para
   assinar na conta de Trusted Signing.
3. No repo público, crie os secrets:
   - `AZURE_TENANT_ID`
   - `AZURE_CLIENT_ID`
   - `AZURE_CLIENT_SECRET`
   - `AZURE_CODESIGN_ENDPOINT` (ex.: `https://eus.codesigning.azure.net/`)
   - `AZURE_CODESIGN_ACCOUNT` (nome da conta)
   - `AZURE_CODESIGN_CERT_PROFILE` (nome do perfil de certificado)
4. Deixe os secrets de PFX vazios (o Azure assina após o build).

## Opção C (só teste local) — certificado autoassinado

Serve apenas para validar que a assinatura "cola" no binário. **Não**
reduz SmartScreen/Defender para os usuários finais.

```powershell
# cria um cert autoassinado (teste)
$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=Vegvisir Test" -CertStoreLocation Cert:\CurrentUser\My
$pwd = ConvertTo-SecureString -String "TROQUE-ESTA-SENHA" -Force -AsPlainText
Export-PfxCertificate -Cert $cert -FilePath .\vegvisir-test.pfx -Password $pwd
# assinar um exe localmente
signtool sign /fd SHA256 /f .\vegvisir-test.pfx /p TROQUE-ESTA-SENHA /tr http://timestamp.digicert.com /td SHA256 .\Vegvisir-win-x64.exe
# verificar
Get-AuthenticodeSignature .\Vegvisir-win-x64.exe | Format-List
```

## "Registrar na Microsoft" (reduzir falsos positivos)

Não existe um "registro de app" que elimine o aviso instantaneamente.
O caminho prático é:

1. **Assinar** o instalador com certificado de CA confiável (acima).
2. **Submeter falso positivo** (se o Defender acusar) em
   https://www.microsoft.com/wdsi/filesubmission (escolha "Microsoft
   Defender Smartscreen" ou "Microsoft Defender" conforme o caso) e
   anexe o `.exe` **assinado**. A Microsoft analisa e whitelista.
3. **Ganhar reputação SmartScreen**: assinaturas OV acumulam reputação com
   o tempo/downloads; EV costuma começar com reputação melhor.

## Checklist de verificação

- [ ] Secrets configurados no repo público (`WINDOWS_CERT_PFX_BASE64` +
      `WINDOWS_CERT_PASSWORD` **ou** os 6 secrets `AZURE_*`).
- [ ] Workflow rodou no Windows e o passo "Verificar assinatura
      Authenticode" mostra `Status : Valid` e o Subject/Issuer corretos.
- [ ] No Windows, botão direito no `.exe` > Propriedades mostra a aba
      **Assinaturas Digitais** com seu certificado e carimbo de tempo.
- [ ] (Se Defender acusar) Submetido em wdsi/filesubmission como falso
      positivo com o binário assinado.

## O que este repo NÃO faz automaticamente

- Não cria/compra certificado (exige ação manual sua + provedor/CA/Azure).
- Não envia submissão ao Microsoft Security Intelligence (exige upload
  manual autenticado). O workflow só prepara e assina o artefato.
