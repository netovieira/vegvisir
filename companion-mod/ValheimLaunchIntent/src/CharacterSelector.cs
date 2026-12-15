using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;

namespace ValheimLaunchIntent
{
    /// <summary>
    /// Best-effort character pre-selection. Uses reflection because Valheim's UI/API
    /// changes across versions and BepInEx does not ship game types.
    ///
    /// This class is intentionally an explicit extension point: if a future Valheim
    /// version breaks the heuristics, add a new strategy method here.
    /// </summary>
    internal static class CharacterSelector
    {
        /// <summary>
        /// Attempt to select the character/profile matching <paramref name="characterName"/>.
        /// Returns true if a selection was applied, false if not (non-fatal).
        /// </summary>
        public static bool TrySelectCharacter(string characterName, Action<string> log)
        {
            if (string.IsNullOrEmpty(characterName))
            {
                log("No last_character in intent; skipping character pre-selection.");
                return false;
            }

            log("Attempting character pre-selection for '" + characterName + "'.");

            bool ok = false;
            try { ok = TrySelectViaFejdStartup(characterName, log) || ok; }
            catch (Exception ex) { log("Character selection via FejdStartup failed: " + ex.Message); }

            try { ok = TrySelectViaPlayerProfileManager(characterName, log) || ok; }
            catch (Exception ex) { log("Character selection via profile manager failed: " + ex.Message); }

            if (!ok)
            {
                log("Could not pre-select character '" + characterName + "'. " +
                    "The user may need to pick it manually. This is non-fatal.");
            }
            return ok;
        }

        /// <summary>
        /// Strategy A: FejdStartup (main menu). Set the profile list selection index
        /// and update the UI if possible.
        /// </summary>
        private static bool TrySelectViaFejdStartup(string characterName, Action<string> log)
        {
            Type fejdType = ValheimReflection.FindType("FejdStartup");
            if (fejdType == null)
            {
                log("FejdStartup type not found (not on main menu yet, or different game version).");
                return false;
            }

            object fejd = ValheimReflection.GetStaticInstance(fejdType);
            if (fejd == null)
            {
                // Some versions expose static fields differently; try static field scan.
                log("FejdStartup instance not available.");
                return false;
            }

            // Find the profile list on the instance.
            object profiles = ValheimReflection.GetInstancePropertyOrField(fejd, "m_profiles", "m_profileList", "profiles");
            if (profiles == null)
            {
                // Some versions store profiles on a static player-profile manager.
                log("FejdStartup has no profile list field; will try other strategies.");
                return false;
            }

            int index = FindProfileIndex(profiles, characterName, log);
            if (index < 0)
            {
                log("Character '" + characterName + "' not found in FejdStartup profile list.");
                return false;
            }

            bool applied = false;

            // Try to set selection index field/property.
            if (ValheimReflection.SetInstancePropertyOrField(fejd, index, "m_profileIndex", "m_selectedProfileIndex", "m_profile"))
            {
                log("Set FejdStartup profile index to " + index + ".");
                applied = true;
            }

            // Try calling common "set profile" / "update" methods.
            applied = TryInvokeProfileSelectMethod(fejd, fejdType, index, characterName, log) || applied;

            // Try to refresh the character list UI.
            TryInvokeAny(fejd, fejdType, log, "UpdateCharacterList", "UpdateProfiles", "SetSelectedProfile",
                "OnCharacterStart", "SetupCharacterSelection");

            return applied;
        }

        /// <summary>
        /// Strategy B: look for a global PlayerProfile / PlayerCustomizaton / Save manager.
        /// </summary>
        private static bool TrySelectViaPlayerProfileManager(string characterName, Action<string> log)
        {
            // Newer/older builds may keep profile selection in a profile manager type.
            string[] typeNames = new string[]
            {
                "PlayerProfile",
                "PlayerProfiles",
                "PlayerProfileManager",
                "SaveData",
                "SaveSystem"
            };

            for (int t = 0; t < typeNames.Length; t++)
            {
                Type type = ValheimReflection.FindType(typeNames[t]);
                if (type == null) continue;

                // Try static "SetActiveProfile" / "LoadPlayerProfile" / etc.
                MethodInfo[] methods = type.GetMethods(ValheimReflection.AllStatic);
                for (int i = 0; i < methods.Length; i++)
                {
                    MethodInfo m = methods[i];
                    if (!IsProfileSelectMethodName(m.Name)) continue;
                    ParameterInfo[] ps = m.GetParameters();
                    // string overload: (string name)
                    if (ps.Length == 1 && ps[0].ParameterType == typeof(string))
                    {
                        try
                        {
                            m.Invoke(null, new object[] { characterName });
                            log("Invoked " + type.Name + "." + m.Name + "(\"" + characterName + "\")");
                            return true;
                        }
                        catch (Exception ex) { log(type.Name + "." + m.Name + " failed: " + ex.InnerException?.Message ?? ex.Message); }
                    }
                }
            }

            return false;
        }

        private static bool IsProfileSelectMethodName(string name)
        {
            if (string.IsNullOrEmpty(name)) return false;
            return name == "SetActiveProfile" || name == "SetSelectedProfile" || name == "SelectProfile"
                || name == "LoadPlayerProfile" || name == "SetCurrentProfile";
        }

        private static bool TryInvokeProfileSelectMethod(object instance, Type type, int index, string name, Action<string> log)
        {
            bool ok = false;
            MethodInfo[] methods = type.GetMethods(ValheimReflection.AllInstance);
            for (int i = 0; i < methods.Length; i++)
            {
                MethodInfo m = methods[i];
                string mn = m.Name;
                if (mn != "SetSelectedProfile" && mn != "SelectProfile" && mn != "SetProfile" && mn != "OnProfileSelected")
                    continue;
                ParameterInfo[] ps = m.GetParameters();
                try
                {
                    if (ps.Length == 1 && (ps[0].ParameterType == typeof(int)))
                    {
                        m.Invoke(instance, new object[] { index });
                        log("Invoked " + type.Name + "." + mn + "(" + index + ")");
                        ok = true;
                    }
                    else if (ps.Length == 1 && ps[0].ParameterType == typeof(string))
                    {
                        m.Invoke(instance, new object[] { name });
                        log("Invoked " + type.Name + "." + mn + "(\"" + name + "\")");
                        ok = true;
                    }
                }
                catch (Exception ex)
                {
                    log(type.Name + "." + mn + " failed: " + (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }
            return ok;
        }

        private static void TryInvokeAny(object instance, Type type, Action<string> log, params string[] methodNames)
        {
            for (int i = 0; i < methodNames.Length; i++)
            {
                string name = methodNames[i];
                try
                {
                    MethodInfo m = ValheimReflection.FindInstanceMethod(type, name, Type.EmptyTypes);
                    if (m == null) continue;
                    m.Invoke(instance, null);
                    log("Invoked " + type.Name + "." + name + "()");
                    return;
                }
                catch (Exception ex)
                {
                    log(type.Name + "." + name + "() failed: " + (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }
        }

        private static int FindProfileIndex(object profiles, string characterName, Action<string> log)
        {
            // profiles can be List<PlayerProfile>, PlayerProfile[], or some custom container.
            IList list = profiles as IList;
            if (list != null)
            {
                for (int i = 0; i < list.Count; i++)
                {
                    object p = list[i];
                    if (ProfileMatches(p, characterName)) return i;
                }
                log("Profile list has " + list.Count + " entries but none matched '" + characterName + "'.");
                return -1;
            }

            // IEnumerable fallback (no indexer) - try to materialize.
            IEnumerable en = profiles as IEnumerable;
            if (en != null)
            {
                int i = 0;
                foreach (object p in en)
                {
                    if (ProfileMatches(p, characterName)) return i;
                    i++;
                }
                log("Profile enumerable had no match for '" + characterName + "'.");
                return -1;
            }

            log("Profile container type not recognized: " + ValheimReflection.DescribeObject(profiles));
            return -1;
        }

        private static bool ProfileMatches(object profile, string wanted)
        {
            if (profile == null) return false;
            // Common field/property names for the character name across Valheim versions.
            string[] nameMembers = new string[]
            {
                "m_playerName", "m_name", "Name", "PlayerName",
                "GetName", "name"
            };

            for (int i = 0; i < nameMembers.Length; i++)
            {
                string member = nameMembers[i];
                // Try as method GetName() first for "GetName".
                if (member == "GetName")
                {
                    try
                    {
                        MethodInfo gm = profile.GetType().GetMethod("GetName", ValheimReflection.AllInstance, null, Type.EmptyTypes, null);
                        if (gm != null)
                        {
                            object v = gm.Invoke(profile, null);
                            string s = v as string;
                            if (string.Equals(s, wanted, StringComparison.Ordinal)) return true;
                        }
                    }
                    catch { }
                    continue;
                }

                string value = ValheimReflection.GetStringMember(profile, member);
                if (string.Equals(value, wanted, StringComparison.Ordinal)) return true;
            }

            // Last resort: ToString() equality (some profile wrappers do this).
            try
            {
                string ts = profile.ToString();
                if (string.Equals(ts, wanted, StringComparison.Ordinal)) return true;
            }
            catch { }

            return false;
        }
    }
}
