final class Parser {
    static String[] parts(String code) {
        return code.split(":");
    }
    static String[] words(String code) { return code.split(" "); }
}
