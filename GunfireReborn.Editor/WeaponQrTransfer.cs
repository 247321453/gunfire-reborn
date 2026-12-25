using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using ZXing;
using ZXing.Common;

namespace GunfireReborn.Editor
{
    internal static class WeaponQrTransfer
    {
        private const string Prefix = "GRW1.";
        private const int MaxDecodedJsonBytes = 1024 * 1024;

        internal static string ToPayload(string json)
        {
            byte[] source = Encoding.UTF8.GetBytes(json ?? throw new ArgumentNullException(nameof(json)));
            using (var output = new MemoryStream())
            {
                using (var deflate = new DeflateStream(output, CompressionMode.Compress, true))
                    deflate.Write(source, 0, source.Length);
                return Prefix + ToBase64Url(output.ToArray());
            }
        }

        internal static string FromPayload(string payload)
        {
            if (string.IsNullOrWhiteSpace(payload) || !payload.StartsWith(Prefix, StringComparison.Ordinal))
                throw new InvalidDataException("这不是有效二维码。");
            byte[] compressed = FromBase64Url(payload.Substring(Prefix.Length));
            using (var input = new MemoryStream(compressed, false))
            using (var deflate = new DeflateStream(input, CompressionMode.Decompress))
            using (var output = new MemoryStream())
            {
                var buffer = new byte[8192];
                int read;
                while ((read = deflate.Read(buffer, 0, buffer.Length)) > 0)
                {
                    if (output.Length + read > MaxDecodedJsonBytes)
                        throw new InvalidDataException("二维码中的数据过大，已停止解压。");
                    output.Write(buffer, 0, read);
                }
                return Encoding.UTF8.GetString(output.ToArray());
            }
        }

        internal static BitmapSource CreateQrCode(string payload, string title)
        {
            const int qrSize = 500;
            const int titleHeight = 100;
            const int canvasHeight = titleHeight + qrSize;
            var writer = new BarcodeWriterPixelData
            {
                Format = BarcodeFormat.QR_CODE,
                Options = new EncodingOptions
                {
                    Width = qrSize,
                    Height = qrSize,
                    Margin = 4,
                    PureBarcode = true
                }
            };
            var pixels = writer.Write(payload);
            var qrBitmap = new WriteableBitmap(pixels.Width, pixels.Height, 96, 96, PixelFormats.Bgra32, null);
            qrBitmap.WritePixels(new Int32Rect(0, 0, pixels.Width, pixels.Height), pixels.Pixels, pixels.Width * 4, 0);
            qrBitmap.Freeze();

            title = string.IsNullOrWhiteSpace(title) ? "枪火重生-宝库武器分享" : title.Trim();
            var visual = new DrawingVisual();
            using (var drawing = visual.RenderOpen())
            {
                drawing.DrawRectangle(System.Windows.Media.Brushes.White, null, new Rect(0, 0, qrSize, canvasHeight));
                var formatted = new FormattedText(
                    title,
                    CultureInfo.GetCultureInfo("zh-CN"),
                    FlowDirection.LeftToRight,
                    new Typeface("Microsoft YaHei UI"),
                    30,
                    System.Windows.Media.Brushes.Black,
                    1.0);
                formatted.MaxTextWidth = qrSize - 40;
                formatted.Trimming = TextTrimming.CharacterEllipsis;
                drawing.DrawText(formatted, new System.Windows.Point((qrSize - formatted.Width) / 2, (titleHeight - formatted.Height) / 2));
                drawing.DrawImage(qrBitmap, new Rect(0, titleHeight, qrSize, qrSize));
            }

            var result = new RenderTargetBitmap(qrSize, canvasHeight, 96, 96, PixelFormats.Pbgra32);
            result.Render(visual);
            result.Freeze();
            return result;
        }

        internal static void SavePng(BitmapSource bitmap, string path)
        {
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(bitmap));
            using (var stream = File.Create(path)) encoder.Save(stream);
        }

        internal static void CopyToClipboard(BitmapSource bitmap, string shareText)
        {
            shareText = string.IsNullOrWhiteSpace(shareText) ? "枪火重生-宝库武器分享" : shareText.Trim();
            var data = new DataObject();
            //data.SetData(DataFormats.UnicodeText, shareText);
            //data.SetData(DataFormats.Text, shareText);
            data.SetImage(bitmap);
            Clipboard.SetDataObject(data, true);
        }

        internal static string DecodeFile(string path)
        {
            var image = new BitmapImage();
            using (var stream = File.OpenRead(path))
            {
                image.BeginInit();
                image.CacheOption = BitmapCacheOption.OnLoad;
                image.StreamSource = stream;
                image.EndInit();
            }
            image.Freeze();
            return DecodeImage(image);
        }

        internal static string DecodeClipboard()
        {
            BitmapSource image = FindBitmap();
            if(image == null) return null;
            return DecodeImage(image);
        }

        private static BitmapSource FindBitmap()
        {
            var data = Clipboard.GetDataObject();
            if (data == null) return null;
#if DEBUG
            Console.WriteLine("start FindBitmap");
#endif

            // ③ PNG（部分场景）
            if (data.GetDataPresent("PNG"))
            {
#if DEBUG
                Console.WriteLine("from Png");
#endif
                if (data.GetData("PNG") is MemoryStream png)
                {
                    var bi = new BitmapImage();
                    bi.BeginInit();
                    bi.StreamSource = png;
                    bi.CacheOption = BitmapCacheOption.OnLoad;
                    bi.EndInit();
                    bi.Freeze();
                    return bi;
                }
            }

            // ④ 实际是文件（QQ“复制图片”有时就是 FileDrop）
            if (data.GetDataPresent(DataFormats.FileDrop))
            {
                var files = (string[])data.GetData(DataFormats.FileDrop);
                var imgFile = files.FirstOrDefault(f =>
                    f.EndsWith(".png", true, null) ||
                    f.EndsWith(".jpg", true, null) ||
                    f.EndsWith(".jpeg", true, null) ||
                    f.EndsWith(".bmp", true, null));
#if DEBUG
                Console.WriteLine("from Uri:" + imgFile);
#endif
                if (imgFile != null)
                {
                    var bi = new BitmapImage(new Uri(imgFile));
                    bi.Freeze();
                    return bi;
                }
            }

            // ② DIB（QQ/截图工具常见）
            if (data.GetDataPresent(DataFormats.Dib))
            {
#if DEBUG
                Console.WriteLine("from Dib");
#endif
                try
                {
                    if (data.GetData(DataFormats.Dib) is MemoryStream ms)
                    {
                        return DibToBitmapSource(ms.ToArray());
                    }
                }
                catch { }
            }

            // ① 标准 WPF Bitmap（最理想）
            if (data.GetDataPresent(DataFormats.Bitmap))
            {
#if DEBUG
                Console.WriteLine("from Bitmap");
#endif
                try
                {
                    if (data.GetData(DataFormats.Bitmap) is BitmapSource bs)
                    {
                        return bs;
                    }
                }
                catch { 
                }
            }

            return null;
        }

        private static Bitmap BitmapSourceToBitmap(BitmapSource source)
        {
            var bitmap = new Bitmap(
                source.PixelWidth,
                source.PixelHeight,
                System.Drawing.Imaging.PixelFormat.Format32bppArgb);

            var data = bitmap.LockBits(
                new Rectangle(0, 0, bitmap.Width, bitmap.Height),
                ImageLockMode.WriteOnly,
                bitmap.PixelFormat);

            source.CopyPixels(
                Int32Rect.Empty,
                data.Scan0,
                data.Height * data.Stride,
                data.Stride);

            bitmap.UnlockBits(data);
            return bitmap;
        }

        private static BitmapSource DibToBitmapSource(byte[] dib)
        {
            // DIB = BITMAPINFOHEADER + 像素
            // 简易做法：用 WinForms 画一层
            using (var ms = new MemoryStream(dib))
            {
                using (var bmp = new System.Drawing.Bitmap(ms))
                {
                    return Imaging.CreateBitmapSourceFromHBitmap(
                        bmp.GetHbitmap(), IntPtr.Zero,
                        Int32Rect.Empty,
                        BitmapSizeOptions.FromEmptyOptions());
                }
            }
        }

        private static string DecodeImage(BitmapSource image)
        {
            if (image == null) throw new InvalidDataException("没有可读取的图片。");
            Bitmap source = BitmapSourceToBitmap(image);

            var reader = new BarcodeReader
            {
                AutoRotate = true,
                Options = new DecodingOptions
                {
                    TryHarder = true,
                    TryInverted = true,
                    PossibleFormats = new[] { BarcodeFormat.QR_CODE }
                }
            };

            var result = reader.Decode(source);
            if (result == null || string.IsNullOrWhiteSpace(result.Text))
                throw new InvalidDataException("图片中没有识别到有效的二维码。");
            return result.Text;
        }

        private static string ToBase64Url(byte[] bytes) => Convert.ToBase64String(bytes)
            .TrimEnd('=').Replace('+', '-').Replace('/', '_');

        private static byte[] FromBase64Url(string text)
        {
            string value = (text ?? "").Replace('-', '+').Replace('_', '/');
            value += new string('=', (4 - value.Length % 4) % 4);
            try { return Convert.FromBase64String(value); }
            catch (System.FormatException error) { throw new InvalidDataException("二维码数据损坏。", error); }
        }
    }
}
