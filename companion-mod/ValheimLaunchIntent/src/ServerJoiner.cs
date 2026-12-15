using System;
using System.Net;
using System.Net.Sockets;
using System.Reflection;

namespace ValheimLaunchIntent
{
    /// <summary>
    /// Best-effort auto-join to a dedicated server. Uses reflection to tolerate
    /// Valheim API differences across versions. All failures are logged and non-fatal.
    /// </summary>
    internal static class ServerJoiner
    {
        public static bool TryJoin(string host, int port, Action<string> log)
        {
            if (string.IsNullOrEmpty(host))
            {
                log("Cannot join: server host is empty.");
                return false;
            }
            if (port <= 0 || port > 65535)
            {
                log("Cannot join: invalid port " + port + ".");
                return false;
            }

            log("Attempting auto-join to " + host + ":" + port + " (no password will be logged or applied).");

            // Strategy 1: ZSteamMatchmaking.instance.QueueServerJoin("host:port") - common in older Valheim.
            try
            {
                if (TryJoinViaZSteamMatchmaking(host, port, log)) return true;
            }
            catch (Exception ex) { log("ZSteamMatchmaking join attempt failed: " + ex.Message); }

            // Strategy 2: FejdStartup.StartJoinServer / JoinServer (direct host join from menu).
            try
            {
                if (TryJoinViaFejdStartup(host, port, log)) return true;
            }
            catch (Exception ex) { log("FejdStartup join attempt failed: " + ex.Message); }

            // Strategy 3: Build a ServerData/ZNet.ServerData-like object and call a join method.
            try
            {
                if (TryJoinViaServerDataObject(host, port, log)) return true;
            }
            catch (Exception ex) { log("ServerData join attempt failed: " + ex.Message); }

            log("Auto-join could not find a compatible Valheim API. " +
                "The game version may be unsupported. Intent was consumed to avoid loops; " +
                "please connect manually to " + host + ":" + port + ".");
            return false;
        }

        private static bool TryJoinViaZSteamMatchmaking(string host, int port, Action<string> log)
        {
            Type t = ValheimReflection.FindType("ZSteamMatchmaking");
            if (t == null)
            {
                log("ZSteamMatchmaking type not found.");
                return false;
            }

            object inst = ValheimReflection.GetStaticInstance(t);
            if (inst == null)
            {
                log("ZSteamMatchmaking instance not available yet.");
                return false;
            }

            string hostPort = host + ":" + port;

            // QueueServerJoin(string) or QueueServerJoin(string, int) variants
            MethodInfo[] methods = t.GetMethods(ValheimReflection.AllInstance);
            for (int i = 0; i < methods.Length; i++)
            {
                MethodInfo m = methods[i];
                if (m.Name != "QueueServerJoin" && m.Name != "JoinServer" && m.Name != "StartJoin") continue;
                ParameterInfo[] ps = m.GetParameters();

                try
                {
                    if (ps.Length == 1 && ps[0].ParameterType == typeof(string))
                    {
                        m.Invoke(inst, new object[] { hostPort });
                        log("Invoked ZSteamMatchmaking." + m.Name + "(\"" + hostPort + "\")");
                        return true;
                    }
                    if (ps.Length == 2 && ps[0].ParameterType == typeof(string) && ps[1].ParameterType == typeof(int))
                    {
                        m.Invoke(inst, new object[] { host, port });
                        log("Invoked ZSteamMatchmaking." + m.Name + "(\"" + host + "\", " + port + ")");
                        return true;
                    }
                }
                catch (Exception ex)
                {
                    log("ZSteamMatchmaking." + m.Name + " failed: " + (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }

            // Some versions use a ServerJoinData struct; try to construct and pass it.
            if (TryJoinWithServerJoinData(inst, t, host, port, log)) return true;

            log("ZSteamMatchmaking found but no compatible join method signature matched.");
            return false;
        }

        private static bool TryJoinViaFejdStartup(string host, int port, Action<string> log)
        {
            Type fejdType = ValheimReflection.FindType("FejdStartup");
            if (fejdType == null)
            {
                log("FejdStartup type not found.");
                return false;
            }
            object fejd = ValheimReflection.GetStaticInstance(fejdType);
            if (fejd == null)
            {
                log("FejdStartup instance not available.");
                return false;
            }

            // Try to find a method that takes a ServerJoinData / ServerData on FejdStartup.
            if (TryJoinWithServerJoinData(fejd, fejdType, host, port, log)) return true;

            // Direct method fallbacks.
            MethodInfo[] methods = fejdType.GetMethods(ValheimReflection.AllInstance);
            for (int i = 0; i < methods.Length; i++)
            {
                MethodInfo m = methods[i];
                string n = m.Name;
                if (n != "JoinServer" && n != "StartJoinServer" && n != "JoinDedicatedServer" && n != "Connect") continue;
                ParameterInfo[] ps = m.GetParameters();
                try
                {
                    if (ps.Length == 2 && ps[0].ParameterType == typeof(string) && ps[1].ParameterType == typeof(int))
                    {
                        m.Invoke(fejd, new object[] { host, port });
                        log("Invoked FejdStartup." + n + "(host, port)");
                        return true;
                    }
                    if (ps.Length == 1 && ps[0].ParameterType == typeof(string))
                    {
                        m.Invoke(fejd, new object[] { host + ":" + port });
                        log("Invoked FejdStartup." + n + "(\"host:port\")");
                        return true;
                    }
                }
                catch (Exception ex)
                {
                    log("FejdStartup." + n + " failed: " + (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }

            log("FejdStartup found but no compatible join method matched.");
            return false;
        }

        private static bool TryJoinViaServerDataObject(string host, int port, Action<string> log)
        {
            // Look for a static Join method on likely types that accept a server data object.
            string[] typeNames = new string[] { "FejdStartup", "ZSteamMatchmaking", "ZNet" };
            for (int t = 0; t < typeNames.Length; t++)
            {
                Type type = ValheimReflection.FindType(typeNames[t]);
                if (type == null) continue;
                object inst = ValheimReflection.GetStaticInstance(type);
                if (inst == null) continue;
                if (TryJoinWithServerJoinData(inst, type, host, port, log)) return true;
            }
            return false;
        }

        /// <summary>
        /// Build a ServerJoinData/ServerData-like object, populate host/port, and pass it
        /// to a Join/QueueServerJoin method. This covers Valheim versions that use the
        /// struct-based join API (e.g. ServerJoinData with m_joinData.m_host/m_port).
        /// </summary>
        private static bool TryJoinWithServerJoinData(object instance, Type instanceType, string host, int port, Action<string> log)
        {
            // Candidate server-data type names seen across Valheim versions.
            string[] dataTypeNames = new string[]
            {
                "ServerJoinData",
                "ZSteamMatchmaking+ServerJoinData",
                "Servers+ServerData",
                "ServerData"
            };

            Type dataType = null;
            for (int i = 0; i < dataTypeNames.Length; i++)
            {
                dataType = ValheimReflection.FindType(dataTypeNames[i]);
                if (dataType != null) break;
            }

            // Also look for nested types named ServerJoinData/ServerData on known owners.
            if (dataType == null)
            {
                dataType = FindNestedType(instanceType, "ServerJoinData");
            }
            if (dataType == null)
            {
                Type zsm = ValheimReflection.FindType("ZSteamMatchmaking");
                if (zsm != null) dataType = FindNestedType(zsm, "ServerJoinData");
            }
            if (dataType == null)
            {
                log("No ServerJoinData/ServerData type found for struct-based join.");
                return false;
            }

            log("Found server-data type: " + dataType.FullName);

            object dataObj = null;
            try { dataObj = Activator.CreateInstance(dataType); }
            catch (Exception ex)
            {
                log("Could not create " + dataType.Name + ": " + ex.Message);
                return false;
            }

            bool populated = PopulateServerData(dataObj, dataType, host, port, log);
            if (!populated)
            {
                log("Could not populate " + dataType.Name + " with host/port.");
                return false;
            }

            // Find a method on the instance that accepts this data type.
            MethodInfo[] methods = instanceType.GetMethods(ValheimReflection.AllInstance);
            for (int i = 0; i < methods.Length; i++)
            {
                MethodInfo m = methods[i];
                if (m.Name != "QueueServerJoin" && m.Name != "JoinServer" && m.Name != "StartJoin" &&
                    m.Name != "Connect" && m.Name != "SetServer") continue;
                ParameterInfo[] ps = m.GetParameters();
                if (ps.Length != 1) continue;
                if (!ps[0].ParameterType.IsAssignableFrom(dataType)) continue;

                try
                {
                    m.Invoke(instance, new object[] { dataObj });
                    log("Invoked " + instanceType.Name + "." + m.Name + "(" + dataType.Name + ") for " + host + ":" + port);
                    return true;
                }
                catch (Exception ex)
                {
                    log(instanceType.Name + "." + m.Name + "(" + dataType.Name + ") failed: " +
                        (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }

            // Also try static methods.
            for (int i = 0; i < methods.Length; i++) { /* instance already covered */ }
            MethodInfo[] statics = instanceType.GetMethods(ValheimReflection.AllStatic);
            for (int i = 0; i < statics.Length; i++)
            {
                MethodInfo m = statics[i];
                if (m.Name != "QueueServerJoin" && m.Name != "JoinServer") continue;
                ParameterInfo[] ps = m.GetParameters();
                if (ps.Length != 1) continue;
                if (!ps[0].ParameterType.IsAssignableFrom(dataType)) continue;
                try
                {
                    m.Invoke(null, new object[] { dataObj });
                    log("Invoked " + instanceType.Name + "." + m.Name + "(" + dataType.Name + ") [static]");
                    return true;
                }
                catch (Exception ex)
                {
                    log(instanceType.Name + "." + m.Name + " static failed: " + (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
                }
            }

            log("No join method accepting " + dataType.Name + " found on " + instanceType.Name + ".");
            return false;
        }

        private static Type FindNestedType(Type owner, string name)
        {
            if (owner == null) return null;
            try
            {
                Type[] nested = owner.GetNestedTypes(ValheimReflection.All);
                for (int i = 0; i < nested.Length; i++)
                {
                    if (nested[i].Name == name) return nested[i];
                }
            }
            catch { }
            return null;
        }

        private static bool PopulateServerData(object dataObj, Type dataType, string host, int port, Action<string> log)
        {
            bool any = false;

            // Newer Valheim: ServerJoinData has m_joinData (ServerMatchmakingData / dedicated)
            // with m_host and m_port, and m_type.
            object joinData = ValheimReflection.GetInstancePropertyOrField(dataObj, "m_joinData", "m_matchmakingData");
            if (joinData != null)
            {
                bool h = ValheimReflection.SetInstancePropertyOrField(joinData, host, "m_host", "m_ipString", "m_address");
                bool p = SetPortOnObject(joinData, port);
                if (h) { log("Set joinData host."); any = true; }
                if (p) { log("Set joinData port."); any = true; }

                // Write back if it's a struct.
                TryWriteBackStruct(dataObj, dataType, joinData, "m_joinData", "m_matchmakingData");
            }

            // Direct host/port on the object (older/simpler shapes).
            if (ValheimReflection.SetInstancePropertyOrField(dataObj, host, "m_host", "m_ipString", "m_address", "Host"))
            {
                log("Set server data host field.");
                any = true;
            }
            if (SetPortOnObject(dataObj, port))
            {
                log("Set server data port field.");
                any = true;
            }

            // Try to set server type to Dedicated if the enum/field exists.
            TrySetDedicatedType(dataObj, dataType, log);

            // Some versions need an IPAddress field.
            TrySetIpAddressField(dataObj, host, log);

            return any;
        }

        private static bool SetPortOnObject(object obj, int port)
        {
            if (obj == null) return false;
            // Try int
            if (ValheimReflection.SetInstancePropertyOrField(obj, port, "m_port", "Port", "port")) return true;
            // Try ushort
            try
            {
                if (ValheimReflection.SetInstancePropertyOrField(obj, (ushort)port, "m_port", "Port", "port")) return true;
            }
            catch { }
            return false;
        }

        private static void TryWriteBackStruct(object parent, Type parentType, object structValue, params string[] names)
        {
            // If m_joinData is a struct property, we need to set it back after mutation.
            for (int i = 0; i < names.Length; i++)
            {
                try
                {
                    FieldInfo fi = parentType.GetField(names[i], ValheimReflection.AllInstance);
                    if (fi != null)
                    {
                        fi.SetValue(parent, structValue);
                        return;
                    }
                    PropertyInfo pi = parentType.GetProperty(names[i], ValheimReflection.AllInstance);
                    if (pi != null && pi.CanWrite)
                    {
                        pi.SetValue(parent, structValue, null);
                        return;
                    }
                }
                catch { }
            }
        }

        private static void TrySetDedicatedType(object dataObj, Type dataType, Action<string> log)
        {
            try
            {
                // Look for m_type / m_serverType field that is an enum containing "Dedicated".
                string[] typeFieldNames = new string[] { "m_type", "m_serverType", "Type" };
                for (int f = 0; f < typeFieldNames.Length; f++)
                {
                    FieldInfo fi = dataType.GetField(typeFieldNames[f], ValheimReflection.AllInstance);
                    if (fi == null) continue;
                    if (!fi.FieldType.IsEnum) continue;
                    try
                    {
                        object dedicated = Enum.Parse(fi.FieldType, "Dedicated", true);
                        fi.SetValue(dataObj, dedicated);
                        log("Set " + typeFieldNames[f] + " = Dedicated.");
                        return;
                    }
                    catch { }

                    // Some builds use a nested enum name like ServerType.Dedicated
                    try
                    {
                        string[] names = Enum.GetNames(fi.FieldType);
                        for (int n = 0; n < names.Length; n++)
                        {
                            if (names[n].IndexOf("Dedicated", StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                fi.SetValue(dataObj, Enum.Parse(fi.FieldType, names[n]));
                                log("Set " + typeFieldNames[f] + " = " + names[n] + ".");
                                return;
                            }
                        }
                    }
                    catch { }
                }
            }
            catch { }
        }

        private static void TrySetIpAddressField(object obj, string host, Action<string> log)
        {
            try
            {
                IPAddress ip;
                if (!IPAddress.TryParse(host, out ip))
                {
                    // Try DNS resolve (best-effort; may block briefly but this is startup).
                    try
                    {
                        IPAddress[] addrs = Dns.GetHostAddresses(host);
                        ip = null;
                        for (int i = 0; i < addrs.Length; i++)
                        {
                            if (addrs[i].AddressFamily == AddressFamily.InterNetwork) { ip = addrs[i]; break; }
                        }
                        if (ip == null && addrs.Length > 0) ip = addrs[0];
                    }
                    catch
                    {
                        return; // DNS failure is non-fatal; host string field may be enough.
                    }
                }
                if (ip == null) return;

                FieldInfo fi = obj.GetType().GetField("m_ipAddress", ValheimReflection.AllInstance);
                if (fi != null && fi.FieldType.IsAssignableFrom(typeof(IPAddress)))
                {
                    fi.SetValue(obj, ip);
                    log("Set m_ipAddress.");
                }
            }
            catch { }
        }
    }
}
