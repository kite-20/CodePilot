final class Address {
    static String label(String code) {
        return Door.render(Parser.parts(code));
    }
}
