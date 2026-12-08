using System;
using System.Linq;
using System.Windows;

namespace GunfireReborn.Editor
{
    public partial class App : Application
    {
        protected override void OnStartup(StartupEventArgs e)
        {
            //CosturaUtility.Initialize();
            base.OnStartup(e);
            try
            {
                var main = new MainWindow(e.Args.FirstOrDefault(arg => arg.EndsWith(".dat", StringComparison.OrdinalIgnoreCase)));
                MainWindow = main;
                main.Show();
            }
            catch (Exception error)
            {
                MessageBox.Show(error.Message, "存档编辑器无法启动", MessageBoxButton.OK, MessageBoxImage.Error);
                Shutdown(1);
            }
        }
    }
}
