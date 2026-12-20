import java.util.*;

public final class PressTest {
    public static void main(String[] args) {
        Object actual0 = Press.discount(60);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("Press case 0: expected " + true + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
