using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using GunfireReborn.Core;
using Microsoft.Win32;

namespace GunfireReborn.Editor
{
    public partial class MainWindow : Window
    {
        public sealed class SlotRow
        {
            public int Number { get; }
            public string Label { get; }
            internal SlotRow(int number, string label) { Number = number; Label = label; }
        }
        private static readonly CultureInfo Invariant = CultureInfo.InvariantCulture;
        private readonly Catalog catalog;
        private SaveDocument document;
        private int? selectedSlot;
        private WeaponSlot loadedWeapon;
        private readonly List<int> inscriptionIds = new List<int>();
        private int[] displayedAtLoad = Array.Empty<int>();
        private string initialPrefixText = "";
        private bool loadingForm, loadingSlots, changed, saved;
        private string lastPickFolder;
        private int PrefixId => (PrefixList.SelectedItem as CatalogEntry)?.id ?? 0;
        private bool PendingWeapon => loadedWeapon != null && (!inscriptionIds.SequenceEqual(displayedAtLoad) ||
            PrefixId != loadedWeapon.PrefixId || PrefixInput.Text.Trim() != initialPrefixText);
        private bool PendingSoul => document != null && SoulInput.Text.Trim() != document.Soul.ToString(Invariant);

        public MainWindow(string initialPath)
        {
            catalog = Catalog.Load();
            lastPickFolder = AppDomain.CurrentDomain.BaseDirectory;
            InitializeComponent();
            InputBindings.Add(new KeyBinding(ApplicationCommands.Open, Key.O, ModifierKeys.Control));
            InputBindings.Add(new KeyBinding(ApplicationCommands.SaveAs, Key.S, ModifierKeys.Control));
            CommandBindings.Add(new CommandBinding(ApplicationCommands.Open, (sender, args) => PromptOpen()));
            CommandBindings.Add(new CommandBinding(ApplicationCommands.SaveAs, (sender, args) => Export(), (sender, args) => args.CanExecute = document != null));
            if (!string.IsNullOrWhiteSpace(initialPath)) Loaded += (sender, args) => Open(initialPath);
        }

        private void OpenClicked(object sender, RoutedEventArgs args) => PromptOpen();
        private void PromptOpen()
        {
            var picker = new OpenFileDialog { Title = "打开存档", Filter = "枪火重生存档 (*.dat)|*.dat|所有文件 (*.*)|*.*", InitialDirectory = lastPickFolder };
            if (picker.ShowDialog(this) == true && ConfirmAbandon())
            {
                lastPickFolder = Path.GetDirectoryName(picker.FileName);
                Open(picker.FileName);
            }
        }
        private void Open(string path) => Try("打开存档失败", () =>
        {
            var candidate = SaveDocument.Load(path, catalog);
            // Validate displayed fields before replacing a previously opened document.
            var first = candidate.SlotNumbers.Select(candidate.GetWeapon).ToArray().FirstOrDefault(x => x != null);
            document = candidate;
            loadingSlots = true;
            try { SlotSearch.Clear(); }
            finally { loadingSlots = false; }
            SoulInput.Text = document.Soul.ToString(Invariant);
            changed = saved = false;
            SoulPanel.IsEnabled = Workspace.IsEnabled = ExportButton.IsEnabled = true;
            RefreshDocument(first?.Slot ?? document.SlotNumbers[0]);
            Status.Text = "存档已打开。编辑完成后点击「另存为…」。";
        });
        private void RefreshDocument(int number, bool clearSearch = false)
        {
            if (clearSearch)
            {
                loadingSlots = true;
                try { SlotSearch.Clear(); }
                finally { loadingSlots = false; }
            }
            Player.Text = $"{document.CharacterName}  ·  等级 {document.CharacterGrade}";
            FileLabel.Text = Path.GetFileName(document.SourcePath);
            FileLabel.ToolTip = document.SourcePath;
            CountLabel.Text = $"{document.WeaponCount} / {document.Capacity}";
            LoadSlot(number);
            RefreshSlots();
            UpdateDirty();
        }
        private void RefreshSlots()
        {
            if (document == null || loadingSlots) return;
            string query = SlotSearch.Text.Trim();
            loadingSlots = true;
            try
            {
                var list = document.SlotNumbers.Select(number =>
                {
                    var weapon = document.GetWeapon(number);
                    return new SlotRow(number, weapon == null ? $"{number:00}   空槽位" : $"{number:00}   {catalog.WeaponName(weapon.WeaponId)}  ·  {catalog.WeaponType(weapon.WeaponId)}");
                }).Where(row => row.Label.IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0).ToArray();
                SlotList.ItemsSource = list;
                SlotList.SelectedItem = list.FirstOrDefault(row => row.Number == selectedSlot);
                if (SlotList.SelectedItem != null) SlotList.ScrollIntoView(SlotList.SelectedItem);
            }
            finally { loadingSlots = false; }
        }
        private void SearchChanged(object sender, TextChangedEventArgs args)
        {
            if (SlotList == null || document == null || loadingSlots) return;
            RefreshSlots();
            if (SlotList.SelectedItem == null && SlotList.Items.Count != 0) SlotList.SelectedIndex = 0;
        }
        private void SlotChanged(object sender, SelectionChangedEventArgs args)
        {
            if (loadingSlots || !(SlotList.SelectedItem is SlotRow row) || row.Number == selectedSlot) return;
            if (!ApplyWeapon(false)) { RefreshSlots(); return; }
            RefreshDocument(row.Number);
        }
        private void SlotDoubleClicked(object sender, MouseButtonEventArgs args)
        {
            if (selectedSlot != null && loadedWeapon == null && args.OriginalSource is DependencyObject source &&
                ItemsControl.ContainerFromElement(SlotList, source) is ListBoxItem) AddWeaponClicked(sender, args);
        }
        private void LoadSlot(int slot)
        {
            loadingForm = true;
            try
            {
                selectedSlot = slot;
                loadedWeapon = document.GetWeapon(slot);
                bool hasWeapon = loadedWeapon != null;

                SlotHeading.Text = hasWeapon ? $"槽位 {slot:00} · {catalog.WeaponName(loadedWeapon.WeaponId)} · {catalog.WeaponType(loadedWeapon.WeaponId)} · #{loadedWeapon.WeaponId}"
                    : $"槽位 {slot:00}";

                WeaponHeading.Text = hasWeapon ? $"{catalog.WeaponDesc(loadedWeapon.WeaponId)}" : "空槽位 · 可以添加武器";
                ChooseWeapon.Content = hasWeapon ? "更换武器…" : "在此添加…";
                DuplicateButton.IsEnabled = DeleteButton.IsEnabled = WeaponForm.IsEnabled = hasWeapon;
                inscriptionIds.Clear();
                displayedAtLoad = hasWeapon ? catalog.SortInscriptions(loadedWeapon.Inscriptions) : Array.Empty<int>();
                inscriptionIds.AddRange(displayedAtLoad);
                RefreshInscriptions();
                var options = new List<CatalogEntry> { new CatalogEntry { id = 0, name = "无前缀" } };
                int currentPrefix = loadedWeapon?.PrefixId ?? 0;
                if (hasWeapon)
                {
                    options.AddRange(catalog.Prefixes.Where(x => x.id == currentPrefix ||
                        (x.mapping_verified && !string.IsNullOrEmpty(x.stat_key) && x.Allows(loadedWeapon.WeaponId))));
                    if (currentPrefix != 0 && catalog.Prefix(currentPrefix) == null)
                        options.Add(new CatalogEntry { id = currentPrefix, name = "未知前缀", mapping_verified = false });
                }
                PrefixList.ItemsSource = options;
                PrefixList.SelectedItem = options.First(x => x.id == currentPrefix);
                initialPrefixText = loadedWeapon?.PrefixValue is decimal value ? CatalogEntry.Format(value) : "";
                PrefixInput.Text = initialPrefixText;
                UpdatePrefixHint();
            }
            finally { loadingForm = false; }
        }
        private void UpdatePrefixHint()
        {
            var selected = PrefixList.SelectedItem as CatalogEntry;
            bool editable = selected != null && selected.id != 0 && selected.mapping_verified && !string.IsNullOrEmpty(selected.stat_key);
            PrefixInput.IsEnabled = editable;
            PrefixHint.Text = selected == null || selected.id == 0
                ? "当前武器不附加前缀。"
                : $"前缀 ID：#{selected.id}" + (editable ? "" : "  ·  此映射未收录；保留原前缀数值。");
        }
        private void PrefixChanged(object sender, SelectionChangedEventArgs args)
        {
            if (loadingForm || PrefixInput == null) return;
            UpdatePrefixHint();
            var entry = PrefixList.SelectedItem as CatalogEntry;
            PrefixInput.Text = entry?.id == loadedWeapon?.PrefixId ? initialPrefixText : entry?.id > 0 ? CatalogEntry.Format(entry.max) : "";
            UpdateDirty();
        }
        private void RefreshInscriptions(int index = 0)
        {
            InscriptionList.ItemsSource = inscriptionIds.Select(catalog.InscriptionOrUnknown).ToArray();
            InscriptionList.SelectedIndex = inscriptionIds.Count > 0 ? Math.Min(index, inscriptionIds.Count - 1) : -1;
            InscriptionHeading.Text = $"词条  {inscriptionIds.Count} / 6";
            ShowInscription();
        }
        private void ShowInscription()
        {
            var entry = InscriptionList.SelectedItem as CatalogEntry;
            InscriptionDetail.Text = entry == null ? "选择一条词条查看 ID。" :
                $"词条 ID：#{entry.id}" + (loadedWeapon != null && !entry.Allows(loadedWeapon.WeaponId) ? "\n此词条不适配当前武器，请在保存前手动移除或替换。" : "");
            RemoveInscriptionButton.IsEnabled = entry != null;
        }
        private void InscriptionChanged(object sender, SelectionChangedEventArgs args) { if (InscriptionDetail != null) ShowInscription(); }
        private string InscriptionRestriction(CatalogEntry entry)
        {
            if (!entry.available) return "不投放";
            if (!entry.Allows(loadedWeapon.WeaponId)) return "不适配当前武器";
            if (inscriptionIds.Contains(entry.id)) return "已添加";
            var selected = inscriptionIds.Select(catalog.Inscription).Where(x => x != null).ToArray();
            if (entry.Gemini && selected.Any(x => x.Gemini)) return "最多一条双子";
            if (entry.quality == "橙色" && selected.Count(x => x.quality == "橙色") >= 3) return "最多三条橙色";
            if (entry.exclude_ids.Intersect(inscriptionIds).Any() || selected.Any(x => x.exclude_ids.Contains(entry.id))) return "与已有词条互斥";
            return null;
        }
        private void AddInscriptionClicked(object sender, RoutedEventArgs args)
        {
            if (loadedWeapon == null) return;
            if (inscriptionIds.Count >= 6) { MessageBox.Show(this, "一把武器最多配置 6 条词条，请先移除一条。", "词条已满"); return; }
            var picker = new ItemPicker(this, "添加武器词条", "可按品质筛选，或关闭适配筛选查看不可添加项及原因。", catalog.Inscriptions, InscriptionRestriction,
                showDescriptionInList: true);
            if (picker.ShowDialog() != true) return;
            var sorted = catalog.SortInscriptions(inscriptionIds.Concat(new[] { picker.Selected.id }));
            inscriptionIds.Clear(); inscriptionIds.AddRange(sorted);
            RefreshInscriptions(inscriptionIds.IndexOf(picker.Selected.id));
            UpdateDirty();
        }
        private void RemoveInscriptionClicked(object sender, RoutedEventArgs args)
        {
            int index = InscriptionList.SelectedIndex;
            if (index < 0) return;
            inscriptionIds.RemoveAt(index);
            RefreshInscriptions(index);
            UpdateDirty();
        }
        private CatalogEntry PickWeapon(string title, string info)
        {
            var picker = new ItemPicker(this, title, info, catalog.Weapons);
            return picker.ShowDialog() == true ? picker.Selected : null;
        }
        private void AddWeaponClicked(object sender, RoutedEventArgs args)
        {
            if (!ApplyWeapon(false)) return;
            Try("无法添加武器", () =>
            {
                int slot = selectedSlot.HasValue && loadedWeapon == null && selectedSlot.Value <= document.Capacity ? selectedSlot.Value : document.NewSlot();
                var weapon = PickWeapon($"在槽位 {slot:00} 添加武器", "按武器名称、类型或 ID 搜索。添加后可以配置词条与前缀。");
                if (weapon == null) return;
                document.UpsertWeapon(slot, weapon.id, Array.Empty<int>(), 0, null);
                FinishSlotEdit(slot, $"已在槽位 {slot:00} 添加武器。");
            });
        }
        private void ReplaceClicked(object sender, RoutedEventArgs args)
        {
            if (loadedWeapon == null) { AddWeaponClicked(sender, args); return; }
            if (!ApplyWeapon(false)) return;
            Try("无法更换武器", () =>
            {
                int slot = loadedWeapon.Slot;
                var weapon = PickWeapon("更换武器", "选择不同武器将替换当前槽位的武器，并清除该武器的词条和前缀。选择同一武器不会重置。");
                if (weapon == null || weapon.id == loadedWeapon.WeaponId) return;
                document.UpsertWeapon(slot, weapon.id, Array.Empty<int>(), 0, null);
                FinishSlotEdit(slot, $"已更换槽位 {slot:00} 的武器。");
            });
        }
        private void DuplicateClicked(object sender, RoutedEventArgs args)
        {
            if (loadedWeapon == null || !ApplyWeapon(false)) return;
            Try("无法复制武器", () =>
            {
                int target = document.DuplicateWeapon(loadedWeapon.Slot);
                FinishSlotEdit(target, $"已复制武器到槽位 {target:00}。");
            });
        }
        private void DeleteClicked(object sender, RoutedEventArgs args)
        {
            if (loadedWeapon == null) return;
            int slot = loadedWeapon.Slot;
            if (MessageBox.Show(this, $"从宝库中移除槽位 {slot:00} 的武器？此槽位未应用的编辑也会被放弃。", "移除武器", MessageBoxButton.YesNo,
                MessageBoxImage.Warning, MessageBoxResult.No) != MessageBoxResult.Yes) return;
            Try("无法移除武器", () => { document.DeleteWeapon(slot); FinishSlotEdit(slot, $"已移除槽位 {slot:00} 的武器。"); });
        }
        private void FinishSlotEdit(int slot, string status) { changed = true; RefreshDocument(slot, true); Status.Text = status; }
        private bool ApplyWeapon(bool notify)
        {
            if (!PendingWeapon) return true;
            return Try("武器修改尚未应用", () =>
            {
                decimal? value = null;
                if (PrefixId != 0)
                {
                    string text = PrefixInput.Text.Trim();
                    if (PrefixId == loadedWeapon.PrefixId && text == initialPrefixText) value = loadedWeapon.PrefixValue;
                    else if (decimal.TryParse(text, NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint, Invariant, out decimal parsed)) value = parsed;
                    else throw new InvalidDataException("请填写有效的前缀数值，小数点请使用“.”。");
                }
                // Sorting for display alone must not reorder a legacy weapon during a prefix-only edit.
                IEnumerable<int> ids = inscriptionIds.SequenceEqual(displayedAtLoad) ? loadedWeapon.Inscriptions : inscriptionIds;
                int slot = loadedWeapon.Slot;
                changed |= document.UpsertWeapon(slot, loadedWeapon.WeaponId, ids, PrefixId, value);
                LoadSlot(slot);
                UpdateDirty();
                if (notify) Status.Text = "武器修改已应用；另存为后才会写入文件。";
            });
        }
        private void ApplyWeaponClicked(object sender, RoutedEventArgs args) => ApplyWeapon(true);
        private bool ApplySoul(bool notify)
        {
            if (document == null) return false;
            return Try("精魄修改尚未应用", () =>
            {
                if (PendingSoul)
                {
                    if (!int.TryParse(SoulInput.Text.Trim(), NumberStyles.Integer, Invariant, out int value) || value < 0)
                        throw new InvalidDataException($"精魄请输入 0 至 {SaveDocument.MAX_SOUL} 之间的整数。");
                    if (document.Soul != value) { document.SetSoul(value); changed = true; }
                    SoulInput.Text = document.Soul.ToString(Invariant);
                }
                UpdateDirty();
                if (notify) Status.Text = "精魄数值已应用；另存为后才会写入文件。";
            });
        }

        private void SoulClicked(object sender, RoutedEventArgs args) => ApplySoul(true);
        private void ExportClicked(object sender, RoutedEventArgs args) => Export();
        private bool Export()
        {
            if (!ApplySoul(false) || !ApplyWeapon(false)) return false;
            var picker = new SaveFileDialog
            {
                Title = "另存为", FileName = Path.GetFileName(document.SourcePath), InitialDirectory = lastPickFolder,
                DefaultExt = ".dat", Filter = "枪火重生存档 (*.dat)|*.dat|所有文件 (*.*)|*.*", AddExtension = true, OverwritePrompt = true
            };
            if (picker.ShowDialog(this) != true) return false;
            lastPickFolder = Path.GetDirectoryName(picker.FileName);
            return Try("保存失败", () =>
            {
                string hash = document.SaveAs(picker.FileName);
                changed = false; saved = true;
                UpdateDirty();
                Status.Text = "已保存：" + picker.FileName;
                Status.ToolTip = Status.Text + "\nSHA-256: " + hash;
                MessageBox.Show(this, $"保存位置：\n{picker.FileName}", "存档已保存", MessageBoxButton.OK, MessageBoxImage.Information);
            });
        }
        private void FormChanged(object sender, TextChangedEventArgs args) => UpdateDirty();
        private void UpdateDirty()
        {
            if (loadingForm || DirtyLabel == null || document == null) return;
            ApplyButton.IsEnabled = PendingWeapon;
            DirtyLabel.Text = changed || PendingWeapon || PendingSoul ? "有未保存的修改" : saved ? "已保存" : "未修改";
        }
        private bool ConfirmAbandon()
        {
            if (!changed && !PendingWeapon && !PendingSoul) return true;
            var decision = MessageBox.Show(this, "是否先保存当前修改？\n选择“否”将放弃未保存的修改。", "还有未保存的修改",
                MessageBoxButton.YesNoCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel);
            return decision == MessageBoxResult.No || (decision == MessageBoxResult.Yes && Export());
        }
        private void ConfirmClose(object sender, CancelEventArgs args) => args.Cancel = !ConfirmAbandon();
        private bool Try(string title, Action action)
        {
            try { action(); return true; }
            catch (Exception error) { MessageBox.Show(this, error.Message, title, MessageBoxButton.OK, MessageBoxImage.Error); return false; }
        }
    }
}
