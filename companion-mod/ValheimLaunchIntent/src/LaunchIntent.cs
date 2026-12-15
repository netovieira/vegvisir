using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace ValheimLaunchIntent
{
    /// <summary>
    /// Parsed representation of the one-shot launch intent written by the Python launcher.
    /// </summary>
    internal sealed class LaunchIntentData
    {
        public int SchemaVersion { get; set; }
        public string Nonce { get; set; }
        public string CreatedAt { get; set; }
        public string Action { get; set; }
        public bool ProfileApplied { get; set; }
        public string LastCharacter { get; set; }

        public string ServerId { get; set; }
        public string ServerName { get; set; }
        public string ServerHost { get; set; }
        public int ServerPort { get; set; }
        public string PasswordHint { get; set; }

        /// <summary>Source file path (for logging/consume). Not serialized.</summary>
        public string SourcePath { get; set; }

        public DateTime? CreatedAtUtc
        {
            get
            {
                if (string.IsNullOrEmpty(CreatedAt)) return null;
                DateTime dt;
                // ISO-8601 round-trip; launcher writes "...Z".
                if (DateTime.TryParse(CreatedAt, CultureInfo.InvariantCulture,
                        DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out dt))
                {
                    return dt.ToUniversalTime();
                }
                return null;
            }
        }

        public static LaunchIntentData Parse(string json, string sourcePath)
        {
            object rootObj = MiniJson.Parse(json);
            var root = rootObj as Dictionary<string, object>;
            if (root == null)
                throw new InvalidDataException("launch_intent root must be a JSON object");

            var data = new LaunchIntentData();
            data.SourcePath = sourcePath;
            data.SchemaVersion = ReadInt(root, "schema_version", 0);
            data.Nonce = ReadString(root, "nonce");
            data.CreatedAt = ReadString(root, "created_at");
            data.Action = ReadString(root, "action");
            data.ProfileApplied = ReadBool(root, "profile_applied", false);
            data.LastCharacter = ReadString(root, "last_character");

            object serverObj;
            if (root.TryGetValue("server", out serverObj) && serverObj is Dictionary<string, object>)
            {
                var server = (Dictionary<string, object>)serverObj;
                data.ServerId = ReadString(server, "id");
                data.ServerName = ReadString(server, "name");
                data.ServerHost = ReadString(server, "host");
                data.ServerPort = ReadInt(server, "port", 0);
                data.PasswordHint = ReadString(server, "password_hint");
            }

            return data;
        }

        private static string ReadString(Dictionary<string, object> obj, string key)
        {
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return null;
            return v as string ?? Convert.ToString(v, CultureInfo.InvariantCulture);
        }

        private static int ReadInt(Dictionary<string, object> obj, string key, int fallback)
        {
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            if (v is long) return (int)(long)v;
            if (v is double) return (int)(double)v;
            if (v is int) return (int)v;
            int parsed;
            if (int.TryParse(Convert.ToString(v, CultureInfo.InvariantCulture), NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed))
                return parsed;
            return fallback;
        }

        private static bool ReadBool(Dictionary<string, object> obj, string key, bool fallback)
        {
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            if (v is bool) return (bool)v;
            return fallback;
        }
    }

    /// <summary>
    /// Minimal JSON parser (object/string/number/bool/null/array) for the known intent schema.
    /// Avoids external dependencies (no Newtonsoft / System.Text.Json in Unity Mono).
    /// Based on the common "MiniJSON" pattern, trimmed for our needs.
    /// </summary>
    internal static class MiniJson
    {
        public static object Parse(string json)
        {
            if (json == null) return null;
            using (var reader = new StringReader(json))
            {
                return ParseValue(new JsonReader(reader));
            }
        }

        private sealed class JsonReader
        {
            private readonly StringReader _reader;
            public JsonReader(StringReader reader) { _reader = reader; }
            public int Peek() { return _reader.Peek(); }
            public int Read() { return _reader.Read(); }
        }

        private static object ParseValue(JsonReader r)
        {
            SkipWhitespace(r);
            int c = r.Peek();
            if (c == -1) return null;
            if (c == '"') return ParseString(r);
            if (c == '{') return ParseObject(r);
            if (c == '[') return ParseArray(r);
            if (c == 't' || c == 'f') return ParseBool(r);
            if (c == 'n') return ParseNull(r);
            if (c == '-' || (c >= '0' && c <= '9')) return ParseNumber(r);
            throw new InvalidDataException("Unexpected JSON token: '" + (char)c + "'");
        }

        private static Dictionary<string, object> ParseObject(JsonReader r)
        {
            var dict = new Dictionary<string, object>(StringComparer.Ordinal);
            r.Read(); // '{'
            while (true)
            {
                SkipWhitespace(r);
                int c = r.Peek();
                if (c == -1) throw new InvalidDataException("Unterminated JSON object");
                if (c == '}') { r.Read(); return dict; }
                if (c != '"') throw new InvalidDataException("Expected string key in JSON object");
                string key = ParseString(r);
                SkipWhitespace(r);
                if (r.Read() != ':') throw new InvalidDataException("Expected ':' after JSON key");
                object value = ParseValue(r);
                dict[key] = value;
                SkipWhitespace(r);
                int next = r.Peek();
                if (next == ',') { r.Read(); continue; }
                if (next == '}') { r.Read(); return dict; }
                throw new InvalidDataException("Expected ',' or '}' in JSON object");
            }
        }

        private static List<object> ParseArray(JsonReader r)
        {
            var list = new List<object>();
            r.Read(); // '['
            while (true)
            {
                SkipWhitespace(r);
                int c = r.Peek();
                if (c == -1) throw new InvalidDataException("Unterminated JSON array");
                if (c == ']') { r.Read(); return list; }
                list.Add(ParseValue(r));
                SkipWhitespace(r);
                int next = r.Peek();
                if (next == ',') { r.Read(); continue; }
                if (next == ']') { r.Read(); return list; }
                throw new InvalidDataException("Expected ',' or ']' in JSON array");
            }
        }

        private static string ParseString(JsonReader r)
        {
            r.Read(); // opening quote
            var sb = new System.Text.StringBuilder();
            while (true)
            {
                int c = r.Read();
                if (c == -1) throw new InvalidDataException("Unterminated JSON string");
                if (c == '"') return sb.ToString();
                if (c == '\\')
                {
                    int e = r.Read();
                    if (e == -1) throw new InvalidDataException("Unterminated JSON escape");
                    switch (e)
                    {
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u':
                            char[] hex = new char[4];
                            for (int i = 0; i < 4; i++)
                            {
                                int h = r.Read();
                                if (h == -1) throw new InvalidDataException("Bad unicode escape");
                                hex[i] = (char)h;
                            }
                            int code;
                            if (int.TryParse(new string(hex), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out code))
                                sb.Append((char)code);
                            else
                                throw new InvalidDataException("Bad unicode escape");
                            break;
                        default:
                            throw new InvalidDataException("Invalid JSON escape: \\" + (char)e);
                    }
                }
                else
                {
                    sb.Append((char)c);
                }
            }
        }

        private static object ParseNumber(JsonReader r)
        {
            var sb = new System.Text.StringBuilder();
            while (true)
            {
                int c = r.Peek();
                if (c == -1) break;
                if ((c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E')
                {
                    sb.Append((char)r.Read());
                }
                else break;
            }
            string s = sb.ToString();
            if (s.IndexOf('.') >= 0 || s.IndexOf('e') >= 0 || s.IndexOf('E') >= 0)
            {
                double d;
                if (double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out d)) return d;
            }
            else
            {
                long l;
                if (long.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out l)) return l;
            }
            double df;
            if (double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out df)) return df;
            throw new InvalidDataException("Invalid JSON number: " + s);
        }

        private static object ParseBool(JsonReader r)
        {
            if (Match(r, "true")) return true;
            if (Match(r, "false")) return false;
            throw new InvalidDataException("Invalid JSON boolean");
        }

        private static object ParseNull(JsonReader r)
        {
            if (Match(r, "null")) return null;
            throw new InvalidDataException("Invalid JSON null");
        }

        private static bool Match(JsonReader r, string word)
        {
            for (int i = 0; i < word.Length; i++)
            {
                if (r.Peek() != word[i]) return false;
                r.Read();
            }
            return true;
        }

        private static void SkipWhitespace(JsonReader r)
        {
            while (true)
            {
                int c = r.Peek();
                if (c == ' ' || c == '\t' || c == '\n' || c == '\r') { r.Read(); continue; }
                break;
            }
        }
    }
}
