import java.util.*;

final class Basket {
    static Map<String,Integer> net(String[] items, int[] changes) {
        Map<String,Integer> result = new TreeMap<>();
        for (int i = 0; i < items.length; i++) {
            result.put(items[i], changes[i]);
        }
        return result;
    }
}
