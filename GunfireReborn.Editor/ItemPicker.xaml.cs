using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using GunfireReborn.Core;

namespace GunfireReborn.Editor
{
    public partial class ItemPicker : Window
    {
        public sealed class Row
        {
            public CatalogEntry Entry { get; }
            public string Status { get; }
            public bool CanChoose => string.IsNullOrEmpty(Status);
            internal Row(CatalogEntry entry, string status) { Entry = entry; Status = status; }
        }
        private readonly Row[] source;
        private readonly bool showDescriptionInList;
        public CatalogEntry Selected { get; private set; }
        internal ItemPicker(Window owner, string title, string explanation, IEnumerable<CatalogEntry> entries,
            Func<CatalogEntry, string> restriction = null, bool showDescriptionInList = false)
        {
            this.showDescriptionInList = showDescriptionInList;
            InitializeComponent();
            if (showDescriptionInList)
            {
                Results.View = (GridView)FindResource("InscriptionResultsView");
                Results.ItemContainerStyle = (Style)FindResource("InscriptionResultRow");
            }
            Owner = owner;
            Title = title;
            Explanation.Text = explanation;
            source = entries.Select(entry => new Row(entry, restriction?.Invoke(entry))).ToArray();
            OnlyUsable.Visibility = restriction == null ? Visibility.Collapsed : Visibility.Visible;
            Categories.ItemsSource = new[] { "全部分类" }.Concat(source.Select(x => x.Entry.Category).Where(x => x.Length != 0).Distinct());
            Categories.SelectedIndex = 0;
            Refresh();
            Loaded += (sender, args) => SearchBox.Focus();
        }
        private void FilterChanged(object sender, RoutedEventArgs args) { if (source != null) Refresh(); }
        private void Refresh()
        {
            string query = SearchBox.Text.Trim();
            string category = Categories.SelectedIndex > 0 ? (string)Categories.SelectedItem : null;
            bool onlyUsable = OnlyUsable.Visibility == Visibility.Visible && OnlyUsable.IsChecked == true;
            var items = source.Where(row => (!onlyUsable || row.CanChoose) && (category == null || row.Entry.Category == category) &&
                row.Entry.SearchText.IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0).ToArray();
            Results.ItemsSource = items;
            Results.SelectedIndex = items.Length == 0 ? -1 : 0;
            ResultCount.Text = $"{items.Length} 项结果";
            UpdateSelection();
        }
        private void ResultChanged(object sender, SelectionChangedEventArgs args) => UpdateSelection();
        private void UpdateSelection()
        {
            if (Detail == null || AcceptButton == null) return;
            var row = Results.SelectedItem as Row;
            AcceptButton.IsEnabled = row?.CanChoose == true;
            if (row == null) { Detail.Text = "没有符合条件的项目。"; return; }
            string detail = showDescriptionInList ? $"词条 ID：#{row.Entry.id}\n名称：{row.Entry.name}" : row.Entry.description ?? row.Entry.name;
            Detail.Text = detail + (row.CanChoose ? "" : "\n不可添加：" + row.Status);
        }
        private void AcceptDoubleClicked(object sender, MouseButtonEventArgs args)
        {
            if (args.OriginalSource is DependencyObject sourceElement && ItemsControl.ContainerFromElement(Results, sourceElement) is ListViewItem) Accept();
        }
        private void AcceptClicked(object sender, RoutedEventArgs args) => Accept();
        private void Accept()
        {
            if (Results.SelectedItem is Row row && row.CanChoose) { Selected = row.Entry; DialogResult = true; }
        }
    }
}
