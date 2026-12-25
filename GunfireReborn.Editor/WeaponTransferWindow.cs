using GunfireReborn.Core;
using System.Collections.Generic;
using System.ComponentModel;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace GunfireReborn.Editor
{
    public sealed class WeaponTransferWindow : Window
    {
        private readonly ListView list;
        private readonly TextBlock count;
        private readonly TextBox shareText;
        private readonly WeaponTransferRow[] rows;
        public WeaponTransferAction Action { get; private set; }
        public IReadOnlyList<WeaponTransfer> SelectedWeapons => rows.Where(row => row.IsSelected).Select(row => row.Weapon).ToArray();
        public string ShareText => shareText.Text.Trim();

        internal WeaponTransferWindow(Window owner, Catalog catalog, IEnumerable<WeaponTransfer> weapons)
        {
            Owner = owner;
            Title = "武器导入 / 导出";
            Width = 1100;
            Height = 600;
            MinWidth = 980;
            MinHeight = 450;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            ShowInTaskbar = false;
            FontFamily = new System.Windows.Media.FontFamily("Microsoft YaHei UI");
            FontSize = 13;

            rows = weapons.Select(weapon => new WeaponTransferRow(weapon, catalog)).ToArray();
            var grid = new Grid { Margin = new Thickness(15) };
            grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            grid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
            grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });

            var explanation = new TextBlock
            {
                Text = "勾选当前宝库中的武器后导出为二维码图片；导入按钮会读取二维码，并在添加前让你勾选要放入空槽位的武器。双子词条会排在每行最前面，悬停词条单元格可以查看描述。",
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 0, 0, 9),
                Foreground = (System.Windows.Media.Brush)Application.Current.FindResource("Muted")
            };
            grid.Children.Add(explanation);

            var titlePanel = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 9) };
            titlePanel.Children.Add(new TextBlock
            {
                Text = "分享标题：",
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(0, 0, 8, 0)
            });
            shareText = new TextBox
            {
                Text = "枪火重生-宝库武器分享",
                Width = 300,
                VerticalContentAlignment = VerticalAlignment.Center,
                ToolTip = "标题会绘制在二维码图片顶部，也会作为剪贴板中的分享文字。"
            };
            titlePanel.Children.Add(shareText);
            Grid.SetRow(titlePanel, 1);
            grid.Children.Add(titlePanel);

            list = new ListView
            {
                SelectionMode = SelectionMode.Single,
                View = WeaponTransferRow.CreateGridView(),
                ItemContainerStyle = WeaponTransferRow.CreateItemStyle(),
                ItemsSource = rows
            };
            list.SelectionChanged += (sender, args) => list.UnselectAll();
            Grid.SetRow(list, 2);
            grid.Children.Add(list);

            var toolbar = new DockPanel { Margin = new Thickness(0, 9, 0, 0) };
            var selectionButtons = new StackPanel { Orientation = Orientation.Horizontal };
            var selectAll = new Button { Content = "全选" };
            selectAll.Click += (sender, args) => SetSelection(true);
            var clear = new Button { Content = "清除选择" };
            clear.Click += (sender, args) => SetSelection(false);
            selectionButtons.Children.Add(selectAll);
            selectionButtons.Children.Add(clear);
            toolbar.Children.Add(selectionButtons);
            count = new TextBlock { VerticalAlignment = VerticalAlignment.Center, Foreground = (System.Windows.Media.Brush)Application.Current.FindResource("Muted") };
            DockPanel.SetDock(count, Dock.Left);
            toolbar.Children.Add(count);
            Grid.SetRow(toolbar, 3);
            grid.Children.Add(toolbar);

            var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 9, 0, 0) };
            var import = new Button { Content = "导入 JSON…" };
            import.Click += (sender, args) => { Action = WeaponTransferAction.Import; DialogResult = true; };
            import.Visibility = Visibility.Collapsed;
            var export = new Button { Content = "导出选中…", Style = (Style)Application.Current.FindResource("Primary") };
            export.Click += (sender, args) => { if (SelectedWeapons.Count != 0) { Action = WeaponTransferAction.Export; DialogResult = true; } };
            var cancel = new Button { Content = "取消", IsCancel = true, Margin = new Thickness(0) };
            buttons.Children.Add(import);
            buttons.Children.Add(export);
            buttons.Children.Add(cancel);
            Grid.SetRow(buttons, 4);
            grid.Children.Add(buttons);
            Content = grid;
            foreach (var row in rows) row.PropertyChanged += RowChanged;
            Loaded += (sender, args) => SetSelection(true);
        }

        private void SetSelection(bool selected)
        {
            foreach (var row in rows) row.IsSelected = selected;
            UpdateCount();
        }

        private void RowChanged(object sender, PropertyChangedEventArgs args)
        {
            if (args.PropertyName == nameof(WeaponTransferRow.IsSelected)) UpdateCount();
        }

        private void UpdateCount() => count.Text = $"当前宝库共 {rows.Length} 把武器，已选择 {rows.Count(row => row.IsSelected)} 把。";
    }
}
