using System;
using BepInEx;
using BepInEx.Logging;
using UnityEngine;

namespace ValheimLaunchIntent
{
    [BepInPlugin(PluginGuid, PluginName, PluginVersion)]
    public sealed class Plugin : BaseUnityPlugin
    {
        public const string PluginGuid = "dev.vm-mod-server-updater.launchintent";
        public const string PluginName = "ValheimLaunchIntent";
        public const string PluginVersion = "0.1.0";

        internal static ManualLogSource LogSource;

        private LaunchIntentData _intent;
        private bool _intentConsumed;
        private bool _applyStarted;
        private bool _joinAttempted;
        private bool _characterAttempted;
        private bool _done;
        private float _elapsed;
        private float _nextAttemptAt;
        private int _attempts;
        private string _lastPhase;

        // Tuning: wait for menus/objects to come up, then retry a few times.
        private const float InitialDelaySeconds = 2.0f;
        private const float RetryIntervalSeconds = 3.0f;
        private const int MaxAttempts = 12; // ~38s total window
        private const float HardTimeoutSeconds = 60.0f;

        private void Awake()
        {
            LogSource = Logger;
            SafeLog("info", PluginName + " " + PluginVersion + " loading (BepInEx).");
            SafeLog("info", "Purpose: consume one-shot launch_intent.json written by vm-mod-server-updater.");

            try
            {
                LoadAndConsumeIntent();
            }
            catch (Exception ex)
            {
                // Never break game startup.
                SafeLog("error", "Unexpected error during intent load: " + ex);
            }
        }

        private void LoadAndConsumeIntent()
        {
            _intent = IntentLocator.TryLoad(msg => SafeLog("info", msg));
            if (_intent == null)
            {
                SafeLog("info", "No actionable launch intent. Plugin idle.");
                _done = true;
                return;
            }

            // Log safe fields only. NEVER log password or password_hint value.
            SafeLog("info", "Intent found: action=" + Safe(_intent.Action)
                + " server_id=" + Safe(_intent.ServerId)
                + " server_name=" + Safe(_intent.ServerName)
                + " host=" + Safe(_intent.ServerHost)
                + " port=" + _intent.ServerPort
                + " last_character=" + Safe(_intent.LastCharacter)
                + " profile_applied=" + _intent.ProfileApplied
                + " schema_version=" + _intent.SchemaVersion
                + " created_at=" + Safe(_intent.CreatedAt)
                + " nonce=" + NoncePreview(_intent.Nonce)
                + " has_password_hint=" + (!string.IsNullOrEmpty(_intent.PasswordHint)));

            string rejection = IntentLocator.Validate(_intent, DateTime.UtcNow);
            if (rejection != null)
            {
                SafeLog("warning", "Rejecting launch intent: " + rejection);
                ConsumeIntent("rejected:" + rejection);
                _intent = null;
                _done = true;
                return;
            }

            // Consume BEFORE applying. This is critical: it prevents loops even if
            // the game crashes mid-join or the join API misbehaves.
            ConsumeIntent("accepted");
            _applyStarted = true;
            _nextAttemptAt = InitialDelaySeconds;
            SafeLog("info", "Intent accepted and consumed. Will attempt character pre-select + auto-join after " + InitialDelaySeconds + "s (best-effort).");
        }

        private void ConsumeIntent(string reason)
        {
            if (_intentConsumed) return;
            if (_intent == null || string.IsNullOrEmpty(_intent.SourcePath))
            {
                _intentConsumed = true;
                return;
            }
            try
            {
                IntentLocator.Consume(_intent.SourcePath, msg => SafeLog("info", msg), reason);
            }
            catch (Exception ex)
            {
                SafeLog("warning", "Consume failed (will not retry to avoid loops): " + ex.Message);
            }
            _intentConsumed = true;
        }

        private void Update()
        {
            if (_done || !_applyStarted || _intent == null) return;

            _elapsed += Time.unscaledDeltaTime;
            if (_elapsed < _nextAttemptAt) return;

            if (_elapsed > HardTimeoutSeconds)
            {
                SafeLog("warning", "Giving up auto-join after " + HardTimeoutSeconds + "s timeout. The game is unaffected; connect manually if needed.");
                _done = true;
                return;
            }

            _attempts++;
            _nextAttemptAt = _elapsed + RetryIntervalSeconds;
            SafeLog("info", "Apply attempt " + _attempts + "/" + MaxAttempts + " (elapsed " + _elapsed.ToString("0.0") + "s)...");

            try
            {
                TickApply();
            }
            catch (Exception ex)
            {
                SafeLog("error", "Apply attempt failed (non-fatal): " + ex.Message);
            }

            if (_joinAttempted && _characterAttempted)
            {
                SafeLog("info", "Launch intent apply finished (joinAttempted=" + _joinAttempted + ", characterAttempted=" + _characterAttempted + ").");
                _done = true;
            }
            else if (_attempts >= MaxAttempts)
            {
                SafeLog("warning", "Reached max attempts (" + MaxAttempts + "). " +
                    "joinAttempted=" + _joinAttempted + " characterAttempted=" + _characterAttempted + ". " +
                    "Giving up (non-fatal).");
                _done = true;
            }
        }

        private void TickApply()
        {
            // 1) Character pre-selection (best-effort). Try even if we can't join yet;
            //    FejdStartup may exist before join APIs are ready.
            if (!_characterAttempted)
            {
                bool selected = CharacterSelector.TrySelectCharacter(_intent.LastCharacter, msg => SafeLog("info", "[character] " + msg));
                if (selected)
                {
                    _characterAttempted = true;
                }
                else if (_attempts >= MaxAttempts)
                {
                    _characterAttempted = true; // stop retrying
                }
                // else: leave false so we retry next tick (cheap, and menu may not be ready yet)
            }

            // 2) Auto-join. Only attempt once we have a FejdStartup/ZSteamMatchmaking context
            //    or after a couple of attempts. We retry because singletons may not be ready.
            if (!_joinAttempted)
            {
                bool joined = ServerJoiner.TryJoin(_intent.ServerHost, _intent.ServerPort, msg => SafeLog("info", "[join] " + msg));
                if (joined)
                {
                    _joinAttempted = true;
                    SafeLog("info", "Auto-join call issued for " + Safe(_intent.ServerHost) + ":" + _intent.ServerPort + ".");
                }
                else
                {
                    // Retry on next tick.
                    SafeLog("info", "Join not applied yet; will retry.");
                }
            }

            // If we already joined, do one more character attempt in case menu loaded late.
            if (_joinAttempted && !string.IsNullOrEmpty(_intent.LastCharacter))
            {
                // One last best-effort character poke; ignore result.
                try { CharacterSelector.TrySelectCharacter(_intent.LastCharacter, msg => SafeLog("debug", "[character/post-join] " + msg)); }
                catch { }
                _characterAttempted = true;
            }

            // Note: we intentionally do NOT apply passwords. password_hint is a reference
            // (e.g. "keyring:...") for the launcher/UI, not a secret for the mod.
        }

        private static string Safe(string s)
        {
            if (s == null) return "<null>";
            // Avoid newlines/control chars in logs.
            return s.Replace("\r", "\\r").Replace("\n", "\\n");
        }

        private static string NoncePreview(string nonce)
        {
            if (string.IsNullOrEmpty(nonce)) return "<empty>";
            if (nonce.Length <= 8) return nonce;
            return nonce.Substring(0, 8) + "...";
        }

        internal static void SafeLog(string level, string message)
        {
            try
            {
                if (LogSource == null)
                {
                    Console.WriteLine("[ValheimLaunchIntent] " + level + ": " + message);
                    return;
                }
                switch (level)
                {
                    case "error": LogSource.LogError(message); break;
                    case "warning": LogSource.LogWarning(message); break;
                    case "debug": LogSource.LogDebug(message); break;
                    default: LogSource.LogInfo(message); break;
                }
            }
            catch
            {
                try { Console.WriteLine("[ValheimLaunchIntent] " + level + ": " + message); } catch { }
            }
        }
    }
}
