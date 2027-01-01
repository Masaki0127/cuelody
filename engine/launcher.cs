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
            Console.Error.WriteLine("Cuelody is not installed here: "+root);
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
