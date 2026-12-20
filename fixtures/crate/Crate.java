final class Crate {
    static String label(String codes) {
        return Sticker.join(Selection.unique(codes.split(",")));
    }
}
