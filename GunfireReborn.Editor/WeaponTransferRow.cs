using GunfireReborn.Core;
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;

namespace GunfireReborn.Editor
{
    public class WeaponTransferRow : INotifyPropertyChanged
    {
        public WeaponTransfer Weapon { get; private set; }
        public string WeaponLabel { get; private set; }
        public string WeaponTooltip { get; private set; }
        private bool isSelected;
        public bool IsSelected
        {
            get => isSelected;
            set
            {
                if (isSelected == value) return;
                isSelected = value;
                PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(IsSelected)));
            }
        }
        public event PropertyChangedEventHandler PropertyChanged;
        public string Inscription1 { get; private set; }
        public string Inscription2 { get; private set; }
        public string Inscription3 { get; private set; }
        public string Inscription4 { get; private set; }
        public string Inscription5 { get; private set; }
        public string Inscription6 { get; private set; }
        public string Inscription1Description { get; private set; }
        public string Inscription2Description { get; private set; }
        public string Inscription3Description { get; private set; }
        public string Inscription4Description { get; private set; }
        public string Inscription5Description { get; private set; }
        public string Inscription6Description { get; private set; }

        internal WeaponTransferRow(WeaponTransfer weapon, Catalog catalog)
        {
            Weapon = weapon;
            var prefixEntry = weapon.PrefixId == 0 ? null : catalog.Prefix(weapon.PrefixId);
            string prefix = prefixEntry?.name ?? (weapon.PrefixId == 0 ? "无前缀" : "未知前缀");
            WeaponLabel = $"{prefix} · {catalog.WeaponName(weapon.WeaponId)}";

            // Keep the source order inside each group, but always show Gemini inscriptions first.
            var entries = (weapon.Inscriptions ?? Array.Empty<int>())
                .OrderByDescending(id => catalog.Inscription(id)?.Gemini == true)
                .Select(id => catalog.InscriptionOrUnknown(id))
                .ToArray();
            var names = entries.Select(entry => entry.name ?? "未知词条").ToArray();
            var descriptions = entries.Select(entry => entry.description ?? "暂无描述").ToArray();

            var tooltipLines = new List<string> { WeaponLabel };
            if (prefixEntry != null)
            {
                if (!string.IsNullOrWhiteSpace(prefixEntry.description) && prefixEntry.description != prefixEntry.name)
                    tooltipLines.Add($"前缀效果：{prefixEntry.description}");
                if (weapon.PrefixValue.HasValue)
                    tooltipLines.Add($"前缀数值：{CatalogEntry.Format(weapon.PrefixValue.Value)}");
            }
            for (int index = 0; index < entries.Length; index++)
                tooltipLines.Add($"{index + 1}. {names[index]}：{descriptions[index]}");
            WeaponTooltip = string.Join(Environment.NewLine, tooltipLines);
            Inscription1 = Value(names, 0); Inscription1Description = Value(descriptions, 0);
            Inscription2 = Value(names, 1); Inscription2Description = Value(descriptions, 1);
            Inscription3 = Value(names, 2); Inscription3Description = Value(descriptions, 2);
            Inscription4 = Value(names, 3); Inscription4Description = Value(descriptions, 3);
            Inscription5 = Value(names, 4); Inscription5Description = Value(descriptions, 4);
            Inscription6 = Value(names, 5); Inscription6Description = Value(descriptions, 5);
        }

        internal static GridView CreateGridView()
        {
            var view = new GridView();
            view.Columns.Add(new GridViewColumn
            {
                Header = "前缀 · 武器",
                Width = 180,
                CellTemplate = WeaponCellTemplate()
            });
            string[] names = { "词条 1", "词条 2", "词条 3", "词条 4", "词条 5", "词条 6" };
            string[] properties = { "Inscription1", "Inscription2", "Inscription3", "Inscription4", "Inscription5", "Inscription6" };
            string[] descriptions = { "Inscription1Description", "Inscription2Description", "Inscription3Description", "Inscription4Description", "Inscription5Description", "Inscription6Description" };
            for (int index = 0; index < properties.Length; index++)
            {
                view.Columns.Add(new GridViewColumn
                {
                    Header = names[index],
                    Width = 140,
                    CellTemplate = CellTemplate(properties[index], descriptions[index])
                });
            }
            return view;
        }

        internal static Style CreateItemStyle()
        {
            var style = new Style(typeof(ListViewItem));
            style.Setters.Add(new Setter(Control.PaddingProperty, new Thickness(6, 8, 6, 8)));
            style.Setters.Add(new Setter(Control.MarginProperty, new Thickness(0, 2, 0, 2)));
            style.Setters.Add(new Setter(Control.HorizontalContentAlignmentProperty, HorizontalAlignment.Stretch));
            return style;
        }

        private static DataTemplate WeaponCellTemplate()
        {
            var panel = new FrameworkElementFactory(typeof(DockPanel));
            var check = new FrameworkElementFactory(typeof(CheckBox));
            check.SetBinding(ToggleButton.IsCheckedProperty, new Binding("IsSelected") { Mode = BindingMode.TwoWay });
            check.SetValue(FrameworkElement.VerticalAlignmentProperty, VerticalAlignment.Center);
            check.SetValue(Control.MarginProperty, new Thickness(0, 0, 8, 0));
            panel.AppendChild(check);

            var text = new FrameworkElementFactory(typeof(TextBlock));
            text.SetBinding(TextBlock.TextProperty, new Binding("WeaponLabel"));
            text.SetBinding(FrameworkElement.ToolTipProperty, new Binding("WeaponTooltip"));
            text.SetValue(TextBlock.TextWrappingProperty, TextWrapping.Wrap);
            text.SetValue(TextBlock.VerticalAlignmentProperty, VerticalAlignment.Center);
            panel.AppendChild(text);
            return new DataTemplate { VisualTree = panel };
        }

        private static DataTemplate CellTemplate(string textProperty, string descriptionProperty)
        {
            var text = new FrameworkElementFactory(typeof(TextBlock));
            text.SetBinding(TextBlock.TextProperty, new Binding(textProperty));
            if (descriptionProperty != null)
                text.SetBinding(FrameworkElement.ToolTipProperty, new Binding(descriptionProperty));
            text.SetValue(TextBlock.TextWrappingProperty, TextWrapping.Wrap);
            text.SetValue(TextBlock.VerticalAlignmentProperty, VerticalAlignment.Center);
            return new DataTemplate { VisualTree = text };
        }

        private static string Value(string[] values, int index) => index < values.Length ? values[index] : "";
    }
}
