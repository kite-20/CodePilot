import java.util.*;

public final class DialTest {
    public static void main(String[] args) {
        Object actual0 = Dial.degrees(25);
        if (!Objects.equals(actual0, 3)) {
            throw new AssertionError("Dial case 0: expected " + 3 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
