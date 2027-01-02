using System;
using System.IO;
using System.Diagnostics;
using System.Text;
class Cuelody {
    static string Quote(string arg) {
        StringBuilder s = new StringBuilder("\"");
        int slashes = 0;
        foreach(char ch in arg) {
            if(ch == '\\') { slashes++; continue; }
            s.Append('\\', ch == '"' ? slashes*2+1 : slashes);
            slashes=0;
            s.Append(ch);
        }
        s.Append('\\', slashes*2);
        return s.Append('"').ToString();
    }
    static int Main(string[] args) {
        string caller = Environment.CurrentDirectory;
        // The engine finds itself through the same variable.
        string root = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "", "Cuelody");
        string python = Path.Combine(root,@"env\Scripts\python.exe");
        if(!File.Exists(python)) {
            string tag = Environment.GetEnvironmentVariable("CUELODY_LANG");
            int i = Array.IndexOf(args, "--lang");
            if(i >= 0 && i+1 < args.Length) tag = args[i+1];
            if(String.IsNullOrEmpty(tag) || tag == "auto") tag = System.Globalization.CultureInfo.CurrentUICulture.Name;
            tag = tag.Replace('_','-').ToLowerInvariant();
            string message = "Cuelody is not installed here: ";
            if(tag.StartsWith("ja")) message = "Cuelody が見つかりません　";
            if(tag.StartsWith("zh")) {
                bool traditional = tag.Contains("hant") || tag.EndsWith("-tw") || tag.EndsWith("-hk") || tag.EndsWith("-mo");
                message = traditional ? "此處未安裝 Cuelody　" : "此处未安装 Cuelody　";
            }
            Console.Error.WriteLine(message+root);
            return 1;
        }
        var p = new ProcessStartInfo(python);
        p.WorkingDirectory=root;
        p.UseShellExecute=false;
        p.Arguments="-I -X utf8 "+Quote(Path.Combine(root,@"app\cuelody.py"))+" --from "+Quote(caller);
        foreach(string a in args) p.Arguments+=" "+Quote(a);
        using(var proc=Process.Start(p)) {proc.WaitForExit(); return proc.ExitCode;}
    }
}
