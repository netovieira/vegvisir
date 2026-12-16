using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace ValheimLaunchIntent
{
    /// <summary>
    /// Locates, reads, validates and consumes (deletes/moves) the launch intent file.
    /// </summary>
    internal static class IntentLocator
    {
        public const string AppFolderName = "vm-mod-server-updater";
        public const string RuntimeFolderName = "runtime";
        public const string IntentFileName = "launch_intent.json";
        public static readonly TimeSpan MaxIntentAge = TimeSpan.FromMinutes(15);

        /// <summary>
        /// Return candidate intent file paths in priority order. The list is de-duplicated.
        /// </summary>
        public static IList<string> GetCandidatePaths(Action<string> log)
        {
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var result = new List<string>();

            Action<string> add = delegate (string p)
            {
                if (string.IsNullOrEmpty(p)) return;
                try
                {
                    // Normalize for dedupe but keep original form for logging friendliness.
                    string full = Path.GetFullPath(p);
                    if (seen.Add(full)) result.Add(full);
                }
                catch
                {
                    // Ignore malformed paths.
                }
            };

            // 1) Primary: ApplicationData (on Windows = %APPDATA%, on Proton/Wine this is the
            //    prefix's virtualized %APPDATA% because Unity runs as a Windows process).
            try
            {
                string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
                if (!string.IsNullOrEmpty(appData))
                {
                    add(Path.Combine(appData, AppFolderName, RuntimeFolderName, IntentFileName));
                }
            }
            catch (Exception ex) { SafeLog(log, "Could not resolve SpecialFolder.ApplicationData: " + ex.Message); }

            // 2) Environment variables (useful in Proton where APPDATA may be odd or when
            //    the launcher ran in the same context). Also check XDG for native Linux runs.
            TryAddEnv(add, "APPDATA", Path.Combine(AppFolderName, RuntimeFolderName, IntentFileName));
            TryAddEnv(add, "XDG_DATA_HOME", Path.Combine(AppFolderName, RuntimeFolderName, IntentFileName));

            // 3) Native Linux fallback: ~/.local/share/vm-mod-server-updater/runtime/launch_intent.json
            //    This helps when the mod runs in a context where ApplicationData is not mapped
            //    to the Linux data dir (or for future non-Proton Linux setups).
            try
            {
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                if (string.IsNullOrEmpty(home))
                    home = Environment.GetEnvironmentVariable("HOME");
                if (!string.IsNullOrEmpty(home))
                {
                    add(Path.Combine(home, ".local", "share", AppFolderName, RuntimeFolderName, IntentFileName));
                }
            }
            catch (Exception ex) { SafeLog(log, "Could not resolve home dir fallback: " + ex.Message); }

            // 4) LocalApplicationData as a last-ditch (sometimes used by launchers).
            try
            {
                string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                if (!string.IsNullOrEmpty(local))
                {
                    add(Path.Combine(local, AppFolderName, RuntimeFolderName, IntentFileName));
                }
            }
            catch (Exception ex) { SafeLog(log, "Could not resolve SpecialFolder.LocalApplicationData: " + ex.Message); }

            return result;
        }

        private static void TryAddEnv(Action<string> add, string envName, string tail)
        {
            try
            {
                string v = Environment.GetEnvironmentVariable(envName);
                if (!string.IsNullOrEmpty(v))
                {
                    add(Path.Combine(v, tail));
                }
            }
            catch { /* ignore */ }
        }

        private static void SafeLog(Action<string> log, string msg)
        {
            try { if (log != null) log(msg); } catch { }
        }

        /// <summary>
        /// Try to find and read the first existing intent file. Returns the parsed intent or null.
        /// The file is NOT consumed here; call Consume() after a decision is made.
        /// </summary>
        public static LaunchIntentData TryLoad(Action<string> log)
        {
            IList<string> candidates = GetCandidatePaths(log);
            for (int i = 0; i < candidates.Count; i++)
            {
                string path = candidates[i];
                try
                {
                    if (!File.Exists(path)) continue;
                    string json = File.ReadAllText(path);
                    if (string.IsNullOrWhiteSpace(json))
                    {
                        SafeLog(log, "Intent file is empty, consuming: " + path);
                        Consume(path, log, "empty");
                        continue;
                    }
                    LaunchIntentData intent = LaunchIntentData.Parse(json, path);
                    SafeLog(log, "Found launch intent at: " + path);
                    return intent;
                }
                catch (Exception ex)
                {
                    // If we found a file but couldn't parse it, consume it so it doesn't
                    // brick future launches. Safety over liveness.
                    SafeLog(log, "Failed to read/parse intent at '" + path + "': " + ex.Message + ". Consuming to avoid loops.");
                    try { Consume(path, log, "parse-error"); } catch { }
                    return null;
                }
            }
            SafeLog(log, "No launch intent file found (checked " + candidates.Count + " candidate path(s)).");
            return null;
        }

        /// <summary>
        /// Validate the intent. Returns null if valid, or a human-readable rejection reason.
        /// </summary>
        public static string Validate(LaunchIntentData intent, DateTime nowUtc)
        {
            if (intent == null) return "intent is null";
            if (intent.SchemaVersion != 1)
                return "unsupported schema_version " + intent.SchemaVersion + " (expected 1)";
            if (string.IsNullOrEmpty(intent.Action))
                return "missing action";
            if (!string.Equals(intent.Action, "connect", StringComparison.OrdinalIgnoreCase))
                return "unsupported action '" + intent.Action + "' (expected 'connect')";
            if (string.IsNullOrEmpty(intent.ServerHost))
                return "missing server.host";
            if (intent.ServerPort <= 0 || intent.ServerPort > 65535)
                return "invalid server.port " + intent.ServerPort;
            if (string.IsNullOrEmpty(intent.Nonce))
                return "missing nonce (refusing to apply unauthenticated/legacy intent)";

            DateTime? created = intent.CreatedAtUtc;
            if (!created.HasValue)
                return "missing or invalid created_at (need ISO-8601 UTC)";

            TimeSpan age = nowUtc - created.Value;
            if (age < TimeSpan.FromMinutes(-5))
                return "created_at is in the future (" + intent.CreatedAt + "); refusing";
            if (age > MaxIntentAge)
                return "intent is stale (age " + (int)age.TotalMinutes + " min, max " + (int)MaxIntentAge.TotalMinutes + " min)";

            return null;
        }

        /// <summary>
        /// Consume the intent file so it cannot affect future normal launches.
        /// Tries delete first; falls back to moving to a .consumed-&lt;timestamp&gt;.json sidecar.
        /// Never throws: consuming is best-effort but we log failures loudly.
        /// </summary>
        public static void Consume(string path, Action<string> log, string reason)
        {
            if (string.IsNullOrEmpty(path)) return;
            try
            {
                if (!File.Exists(path))
                {
                    // Also try to clean up the common sidecar name if somehow left behind: not needed.
                    return;
                }

                // Attempt 1: delete.
                try
                {
                    File.Delete(path);
                    SafeLog(log, "Consumed launch intent (deleted, reason=" + reason + "): " + path);
                    return;
                }
                catch (Exception delEx)
                {
                    SafeLog(log, "Delete failed for intent (" + delEx.Message + "), trying move...");
                }

                // Attempt 2: move/rename to a consumed sidecar next to it.
                string dir = Path.GetDirectoryName(path);
                string stamp = DateTime.UtcNow.ToString("yyyyMMddHHmmss", CultureInfo.InvariantCulture);
                string consumedName = "launch_intent.consumed-" + stamp + "-" + SanitizeReason(reason) + ".json";
                string dest = Path.Combine(dir ?? ".", consumedName);
                try
                {
                    if (File.Exists(dest)) File.Delete(dest);
                    File.Move(path, dest);
                    SafeLog(log, "Consumed launch intent (moved, reason=" + reason + "): " + dest);
                    return;
                }
                catch (Exception moveEx)
                {
                    SafeLog(log, "Move failed for intent (" + moveEx.Message + "), trying truncate...");
                }

                // Attempt 3: truncate (last resort) so it won't parse/apply next time.
                try
                {
                    File.WriteAllText(path, "{\"consumed\":true,\"reason\":\"" + SanitizeReason(reason) + "\"}");
                    SafeLog(log, "Consumed launch intent (truncated marker, reason=" + reason + "): " + path);
                }
                catch (Exception truncEx)
                {
                    SafeLog(log, "WARNING: could not consume intent file '" + path + "': " + truncEx.Message +
                        ". Manual deletion may be required to prevent re-apply.");
                }
            }
            catch (Exception ex)
            {
                SafeLog(log, "WARNING: unexpected error consuming intent '" + path + "': " + ex.Message);
            }
        }

        private static string SanitizeReason(string reason)
        {
            if (string.IsNullOrEmpty(reason)) return "unknown";
            var chars = new char[reason.Length];
            int n = 0;
            for (int i = 0; i < reason.Length && n < 40; i++)
            {
                char c = reason[i];
                if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_')
                    chars[n++] = c;
                else
                    chars[n++] = '-';
            }
            return new string(chars, 0, n);
        }
    }
}
