using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;

namespace ValheimLaunchIntent
{
    /// <summary>
    /// Reflection helpers for talking to Valheim's game APIs across versions.
    /// All access is defensive: missing members return null/false instead of throwing.
    /// </summary>
    internal static class ValheimReflection
    {
        public static readonly BindingFlags AllInstance = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
        public static readonly BindingFlags AllStatic = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
        public static readonly BindingFlags All = AllInstance | AllStatic;

        public static Type FindType(string fullName)
        {
            if (string.IsNullOrEmpty(fullName)) return null;
            try
            {
                foreach (Assembly asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    try
                    {
                        Type t = asm.GetType(fullName, false);
                        if (t != null) return t;
                    }
                    catch { /* dynamic/ broken assembly */ }
                }
            }
            catch { }
            return null;
        }

        public static Type FindTypeByNames(params string[] names)
        {
            if (names == null) return null;
            for (int i = 0; i < names.Length; i++)
            {
                Type t = FindType(names[i]);
                if (t != null) return t;
            }
            return null;
        }

        public static object GetStaticPropertyOrField(Type type, params string[] names)
        {
            if (type == null || names == null) return null;
            for (int i = 0; i < names.Length; i++)
            {
                string name = names[i];
                try
                {
                    PropertyInfo pi = type.GetProperty(name, AllStatic);
                    if (pi != null && pi.GetIndexParameters().Length == 0)
                    {
                        object v = pi.GetValue(null, null);
                        if (v != null) return v;
                    }
                }
                catch { }
                try
                {
                    FieldInfo fi = type.GetField(name, AllStatic);
                    if (fi != null)
                    {
                        object v = fi.GetValue(null);
                        if (v != null) return v;
                    }
                }
                catch { }
            }
            return null;
        }

        public static object GetInstancePropertyOrField(object obj, params string[] names)
        {
            if (obj == null || names == null) return null;
            Type type = obj.GetType();
            for (int i = 0; i < names.Length; i++)
            {
                string name = names[i];
                try
                {
                    PropertyInfo pi = type.GetProperty(name, AllInstance);
                    if (pi != null && pi.GetIndexParameters().Length == 0)
                    {
                        object v = pi.GetValue(obj, null);
                        if (v != null) return v;
                    }
                }
                catch { }
                try
                {
                    FieldInfo fi = type.GetField(name, AllInstance);
                    if (fi != null)
                    {
                        object v = fi.GetValue(obj);
                        if (v != null) return v;
                    }
                }
                catch { }
            }
            return null;
        }

        public static bool SetInstancePropertyOrField(object obj, object value, params string[] names)
        {
            if (obj == null || names == null) return false;
            Type type = obj.GetType();
            for (int i = 0; i < names.Length; i++)
            {
                string name = names[i];
                try
                {
                    PropertyInfo pi = type.GetProperty(name, AllInstance);
                    if (pi != null && pi.CanWrite && pi.GetIndexParameters().Length == 0)
                    {
                        if (IsAssignable(pi.PropertyType, value))
                        {
                            pi.SetValue(obj, value, null);
                            return true;
                        }
                    }
                }
                catch { }
                try
                {
                    FieldInfo fi = type.GetField(name, AllInstance);
                    if (fi != null && !fi.IsInitOnly)
                    {
                        if (IsAssignable(fi.FieldType, value))
                        {
                            fi.SetValue(obj, value);
                            return true;
                        }
                    }
                }
                catch { }
            }
            return false;
        }

        public static bool SetStaticPropertyOrField(Type type, object value, params string[] names)
        {
            if (type == null || names == null) return false;
            for (int i = 0; i < names.Length; i++)
            {
                string name = names[i];
                try
                {
                    PropertyInfo pi = type.GetProperty(name, AllStatic);
                    if (pi != null && pi.CanWrite && pi.GetIndexParameters().Length == 0)
                    {
                        if (IsAssignable(pi.PropertyType, value))
                        {
                            pi.SetValue(null, value, null);
                            return true;
                        }
                    }
                }
                catch { }
                try
                {
                    FieldInfo fi = type.GetField(name, AllStatic);
                    if (fi != null && !fi.IsInitOnly)
                    {
                        if (IsAssignable(fi.FieldType, value))
                        {
                            fi.SetValue(null, value);
                            return true;
                        }
                    }
                }
                catch { }
            }
            return false;
        }

        private static bool IsAssignable(Type targetType, object value)
        {
            if (value == null) return !targetType.IsValueType;
            return targetType.IsAssignableFrom(value.GetType());
        }

        public static MethodInfo FindInstanceMethod(Type type, string name, Type[] paramTypes)
        {
            if (type == null || name == null) return null;
            try
            {
                // Try exact signature first.
                if (paramTypes != null)
                {
                    MethodInfo mi = type.GetMethod(name, AllInstance, null, paramTypes, null);
                    if (mi != null) return mi;
                }
                // Then any overload with that name.
                MethodInfo[] methods = type.GetMethods(AllInstance);
                for (int i = 0; i < methods.Length; i++)
                {
                    if (methods[i].Name == name) return methods[i];
                }
            }
            catch { }
            return null;
        }

        public static MethodInfo FindStaticMethod(Type type, string name, Type[] paramTypes)
        {
            if (type == null || name == null) return null;
            try
            {
                if (paramTypes != null)
                {
                    MethodInfo mi = type.GetMethod(name, AllStatic, null, paramTypes, null);
                    if (mi != null) return mi;
                }
                MethodInfo[] methods = type.GetMethods(AllStatic);
                for (int i = 0; i < methods.Length; i++)
                {
                    if (methods[i].Name == name) return methods[i];
                }
            }
            catch { }
            return null;
        }

        public static MethodInfo FindAnyMethod(Type type, string name)
        {
            if (type == null || name == null) return null;
            try
            {
                MethodInfo[] methods = type.GetMethods(All);
                for (int i = 0; i < methods.Length; i++)
                {
                    if (methods[i].Name == name) return methods[i];
                }
            }
            catch { }
            return null;
        }

        public static object Invoke(object instance, MethodInfo method, object[] args)
        {
            if (method == null) return null;
            return method.Invoke(instance, args);
        }

        public static object GetStaticInstance(Type type)
        {
            if (type == null) return null;
            // Common singleton patterns in Valheim.
            object v = GetStaticPropertyOrField(type, "instance", "Instance", "m_instance", "s_instance");
            return v;
        }

        public static string DescribeObject(object obj)
        {
            if (obj == null) return "<null>";
            try { return obj.GetType().FullName; } catch { return "<unknown>"; }
        }

        public static IEnumerable Enumerate(object collection)
        {
            if (collection == null) yield break;
            IEnumerable en = collection as IEnumerable;
            if (en == null) yield break;
            foreach (object item in en) yield return item;
        }

        public static string GetStringMember(object obj, params string[] names)
        {
            object v = GetInstancePropertyOrField(obj, names);
            if (v == null) return null;
            return v as string ?? v.ToString();
        }
    }
}
