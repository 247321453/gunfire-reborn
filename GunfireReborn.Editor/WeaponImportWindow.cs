using GunfireReborn.Core;
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace GunfireReborn.Editor
{
    public enum WeaponTransferAction { Export, Import }

    public partial class MainWindow
    {
        public sealed class WeaponImportWindow : Window
        {
            private readonly int maximum;
            private readonly TextBlock count;
            private readonly Button accept;
            private readonly ListView list;
            private readonly WeaponTransferRow[] rows;
            private bool changingSelection;

            public IReadOnlyList<WeaponTransfer> SelectedWeapons => rows.Where(row => row.IsSelected)
                .Select(row => row.Weapon).ToArray();

            internal WeaponImportWindow(Window owner, Catalog catalog, IReadOnlyList<WeaponTransfer> weapons, int maximum)
            {
                Owner = owner;
                this.maximum = Math.Min(Math.Max(maximum, 0), weapons.Count);
                Title = "选择要导入的武器";
                Width = 1200;
                Height = 640;
                MinWidth = 980;
                MinHeight = 480;
                WindowStartupLocation = WindowStartupLocation.CenterOwner;
                ShowInTaskbar = false;
                FontFamily = new System.Windows.Media.FontFamily("Microsoft YaHei UI");
                FontSize = 13;
                rows = weapons.Select(weapon => new WeaponTransferRow(weapon, catalog)).ToArray();

                var grid = new Grid { Margin = new Thickness(15) };
                grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
                grid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
                grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
                grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });

                var explanation = new TextBlock
                {
                    Text = $"文件中有 {weapons.Count} 把当前宝库没有的武器。当前最多可以添加 {this.maximum} 把；已默认选择前 {this.maximum} 把，完全相同的武器已自动跳过。双子词条会排在每行最前面，悬停词条单元格可以查看描述。",
                    TextWrapping = TextWrapping.Wrap,
                    Margin = new Thickness(0, 0, 0, 9),
                    Foreground = (System.Windows.Media.Brush)Application.Current.FindResource("Muted")
                };
                grid.Children.Add(explanation);

                list = new ListView
                {
                    SelectionMode = SelectionMode.Single,
                    View = WeaponTransferRow.CreateGridView(),
                    ItemContainerStyle = WeaponTransferRow.CreateItemStyle(),
                    ItemsSource = rows
                };
                list.SelectionChanged += (sender, args) => list.UnselectAll();
                Grid.SetRow(list, 1);
                grid.Children.Add(list);

                var toolbar = new DockPanel { Margin = new Thickness(0, 9, 0, 0) };
                var selectAll = new Button { Content = "按空槽位上限选择" };
                selectAll.Click += (sender, args) => SelectUpToLimit();
                var clear = new Button { Content = "清除选择" };
                clear.Click += (sender, args) => SetSelection(false);
                toolbar.Children.Add(selectAll);
                toolbar.Children.Add(clear);
                count = new TextBlock { VerticalAlignment = VerticalAlignment.Center, Foreground = (System.Windows.Media.Brush)Application.Current.FindResource("Muted") };
                toolbar.Children.Add(count);
                Grid.SetRow(toolbar, 2);
                grid.Children.Add(toolbar);

                var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 9, 0, 0) };
                accept = new Button { Content = "导入选中", Style = (Style)Application.Current.FindResource("Primary"), IsDefault = true };
                accept.Click += (sender, args) => { if (SelectedWeapons.Count != 0) DialogResult = true; };
                var cancel = new Button { Content = "取消", IsCancel = true, Margin = new Thickness(0) };
                buttons.Children.Add(accept);
                buttons.Children.Add(cancel);
                Grid.SetRow(buttons, 3);
                grid.Children.Add(buttons);
                Content = grid;
                foreach (var row in rows) row.PropertyChanged += RowChanged;
                Loaded += (sender, args) => SelectUpToLimit();
            }

            private void SelectUpToLimit()
            {
                changingSelection = true;
                foreach (var row in rows) row.IsSelected = false;
                foreach (var row in rows.Take(maximum)) row.IsSelected = true;
                changingSelection = false;
                UpdateCount();
            }

            private void SetSelection(bool selected)
            {
                changingSelection = true;
                foreach (var row in rows) row.IsSelected = selected;
                if (selected && rows.Count(row => row.IsSelected) > maximum)
                    foreach (var row in rows.Skip(maximum)) row.IsSelected = false;
                changingSelection = false;
                UpdateCount();
            }

            private void RowChanged(object sender, PropertyChangedEventArgs args)
            {
                if (args.PropertyName != nameof(WeaponTransferRow.IsSelected)) return;
                if (!changingSelection && rows.Count(row => row.IsSelected) > maximum)
                {
                    changingSelection = true;
                    ((WeaponTransferRow)sender).IsSelected = false;
                    changingSelection = false;
                }
                UpdateCount();
            }

            private void UpdateCount()
            {
                int selected = rows.Count(row => row.IsSelected);
                count.Text = $"已选择 {selected} / {maximum} 把；未选中的武器不会导入。";
                accept.IsEnabled = selected != 0;
            }
        }
    }
}
